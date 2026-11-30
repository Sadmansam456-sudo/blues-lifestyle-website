from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from core.models import ActiveModel, TimeStampedModel, check_constraint


class LedgerError(Exception):
    """Raised when something tries to edit or delete the stock ledger."""


class Location(ActiveModel):
    class Type(models.TextChoices):
        OUTLET = "outlet", "Outlet"
        WAREHOUSE = "warehouse", "Warehouse"
        POPUP = "popup", "Pop-up event"

    name = models.CharField(max_length=120)
    code = models.CharField(max_length=20, unique=True)
    location_type = models.CharField(max_length=12, choices=Type.choices)
    pathao_store_id = models.CharField(max_length=30, blank=True, help_text="Pickup store ID in Pathao.")
    # Pop-up event fields
    event_start = models.DateField(null=True, blank=True)
    event_end = models.DateField(null=True, blank=True)
    event_setup_cost = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    event_marketing_budget = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    event_marketing_spent = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))

    def clean(self):
        if self.location_type == self.Type.POPUP:
            if not (self.event_start and self.event_end):
                raise ValidationError("Pop-up events need a start and end date.")
            if self.event_end < self.event_start:
                raise ValidationError({"event_end": "End date is before the start date."})

    @property
    def is_open(self):
        """Active and, for pop-ups, not past the end date. Safe to use without a scheduled job."""
        if not self.is_active:
            return False
        if self.location_type == self.Type.POPUP and self.event_end:
            return self.event_end >= timezone.localdate()
        return True

    @classmethod
    def deactivate_expired_popups(cls):
        """Run daily (cPanel cron) so expired pop-ups are stored as inactive."""
        return cls.objects.filter(
            location_type=cls.Type.POPUP, is_active=True, event_end__lt=timezone.localdate()
        ).update(is_active=False)

    def __str__(self):
        return self.name


class StockLevel(TimeStampedModel):
    """Fast copy of the current count. Only change it via services.post_movement()."""
    
    variant = models.ForeignKey("catalog.ProductVariant", on_delete=models.PROTECT, related_name="stock_levels")
    location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="stock_levels")
    quantity = models.IntegerField(default=0)
    def __str__(self):
        return f"{self.variant} at {self.location}: {self.quantity}"
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["variant", "location"], name="uniq_stock_variant_location"),
            check_constraint(models.Q(quantity__gte=0), "stock_level_not_negative"),
        ]


class ImmutableQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise LedgerError("Stock movements cannot be edited. Post an adjustment instead.")

    def delete(self):
        raise LedgerError("Stock movements cannot be deleted. Post an adjustment instead.")


class StockMovement(models.Model):
    """The stock ledger. Rows are never edited or deleted; counts are the sum of movements."""
    def __str__(self):
        return f"{self.get_movement_type_display()} {self.quantity:+d} {self.variant}"
    class Type(models.TextChoices):
        OPENING = "opening", "Opening balance"
        RECEIPT = "receipt", "Goods received"
        SALE = "sale", "Sale"
        RETURN_TO_STOCK = "return_to_stock", "Return (back in stock)"
        DAMAGED_WRITE_OFF = "damaged_write_off", "Damaged write-off"
        TRANSFER_OUT = "transfer_out", "Transfer out"
        TRANSFER_IN = "transfer_in", "Transfer in"
        ADJUSTMENT = "adjustment", "Adjustment"

    variant = models.ForeignKey("catalog.ProductVariant", on_delete=models.PROTECT, related_name="movements")
    location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="movements")
    quantity = models.IntegerField(help_text="Positive = stock in, negative = stock out.")
    movement_type = models.CharField(max_length=20, choices=Type.choices)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                    help_text="Cost per unit at the time, for stock-value and event reports.")
    occurred_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name="+")
    transfer = models.ForeignKey("StockTransfer", null=True, blank=True, on_delete=models.PROTECT, related_name="movements")
    order_item = models.ForeignKey("sales.OrderItem", null=True, blank=True, on_delete=models.PROTECT, related_name="movements")
    return_item = models.ForeignKey("sales.ReturnItem", null=True, blank=True, on_delete=models.PROTECT, related_name="movements")
    note = models.CharField(max_length=255, blank=True)

    objects = ImmutableQuerySet.as_manager()

    class Meta:
        indexes = [models.Index(fields=["variant", "location"]), models.Index(fields=["occurred_at"])]
        constraints = [check_constraint(~models.Q(quantity=0), "movement_quantity_not_zero")]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise LedgerError("Stock movements cannot be edited. Post an adjustment instead.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise LedgerError("Stock movements cannot be deleted. Post an adjustment instead.")


class StockTransfer(TimeStampedModel):
    """Warehouse to outlet, outlet to pop-up, pop-up back to warehouse, and so on."""
    def __str__(self):
        return f"Transfer {self.pk}: {self.from_location} to {self.to_location}"
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        IN_TRANSIT = "in_transit", "In transit"
        RECEIVED = "received", "Received"
        CANCELLED = "cancelled", "Cancelled"

    from_location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="transfers_out")
    to_location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="transfers_in")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    sent_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=255, blank=True)

    def clean(self):
        if self.from_location_id and self.from_location_id == self.to_location_id:
            raise ValidationError("From and to locations must differ.")


class StockTransferItem(models.Model):
    transfer = models.ForeignKey(StockTransfer, on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey("catalog.ProductVariant", on_delete=models.PROTECT, related_name="+")
    quantity_sent = models.PositiveIntegerField()
    quantity_received = models.PositiveIntegerField(null=True, blank=True)
    def __str__(self):
        return f"{self.variant} x {self.quantity_sent}"
    class Meta:
        constraints = [models.UniqueConstraint(fields=["transfer", "variant"], name="uniq_transfer_variant")]


class PurchaseOrderQuerySet(models.QuerySet):
    def delete(self):
        raise ValidationError("Bulk purchase-order deletion is disabled; use the audited Owner admin action.")


class PurchaseOrder(TimeStampedModel):
    """Basic goods-in document. Receiving posts RECEIPT movements; do not edit stock by hand."""
    def __str__(self):
        return self.po_number or f"PO {self.pk}"
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ORDERED = "ordered", "Ordered"
        PARTIAL = "partial", "Partially received"
        RECEIVED = "received", "Received"
        CANCELLED = "cancelled", "Cancelled"

    supplier = models.ForeignKey("catalog.Supplier", on_delete=models.PROTECT, related_name="purchase_orders")
    location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="purchase_orders",
                                 help_text="Where the goods will be received.")
    po_number = models.CharField(max_length=30, unique=True, null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    ordered_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    objects = PurchaseOrderQuerySet.as_manager()

    def delete(self, *args, deleted_by=None, **kwargs):
        if not deleted_by or not (deleted_by.is_superuser or getattr(deleted_by, "is_owner", False)):
            raise ValidationError("Only an Owner may delete a purchase order.")
        if self.status != self.Status.DRAFT or self.items.filter(quantity_received__gt=0).exists():
            raise ValidationError("Only an unreceived draft purchase order may be deleted.")
        snapshot = {"supplier": self.supplier.name, "location": self.location.name,
                    "status": self.status, "notes": self.notes,
                    "items": list(self.items.values("variant__sku", "quantity_ordered", "quantity_received", "unit_cost"))}
        PurchaseOrderDeletionLog.objects.create(
            po_number=self.po_number or str(self.pk), deleted_by=deleted_by, snapshot=snapshot,
        )
        return super().delete(*args, **kwargs)

    def save(self, *args, **kwargs):
        creating = self._state.adding
        super().save(*args, **kwargs)
        if creating and not self.po_number:
            self.po_number = f"PO-{self.pk:05d}"
            super().save(update_fields=["po_number"])

    def __str__(self):
        return self.po_number or f"PO {self.pk}"


class PurchaseOrderItem(models.Model):
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey("catalog.ProductVariant", on_delete=models.PROTECT, related_name="purchase_items")
    quantity_ordered = models.PositiveIntegerField()
    quantity_received = models.PositiveIntegerField(default=0)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2)
    def __str__(self):
        return f"{self.variant} x {self.quantity_ordered}"
    class Meta:
        constraints = [models.UniqueConstraint(fields=["purchase_order", "variant"], name="uniq_po_variant")]


class ShootReservation(TimeStampedModel):
    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        ACTIVE = "active", "Active"
        RESOLVED = "resolved", "Resolved"
        CANCELLED = "cancelled", "Cancelled"

    name = models.CharField(max_length=160)
    scheduled_at = models.DateTimeField()
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PLANNED)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="created_shoot_reservations")
    resolved_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Shoot {self.name} ({self.get_status_display()})"


class ShootReservationItem(models.Model):
    reservation = models.ForeignKey(ShootReservation, on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey("catalog.ProductVariant", on_delete=models.PROTECT, related_name="shoot_reservations")
    source_location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="shoot_reservation_items")
    quantity_reserved = models.PositiveIntegerField()
    quantity_returned = models.PositiveIntegerField(default=0)
    quantity_written_off = models.PositiveIntegerField(default=0)
    return_quantity = models.PositiveIntegerField(default=0)
    write_off_quantity = models.PositiveIntegerField(default=0)
    due_at = models.DateTimeField(null=True, blank=True)
    returned_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="confirmed_shoot_returns")
    returned_at = models.DateTimeField(null=True, blank=True)
    write_off_reason = models.TextField(blank=True)
    written_off_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="shoot_stock_writeoffs")
    written_off_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["reservation", "variant", "source_location"], name="uniq_shoot_reservation_variant_location")]

    def clean(self):
        if self.quantity_returned + self.quantity_written_off > self.quantity_reserved:
            raise ValidationError("Returned plus written-off quantity cannot exceed the reserved quantity.")

    def __str__(self):
        return f"{self.variant} x {self.quantity_reserved} for {self.reservation}"


class PurchaseOrderDeletionLog(models.Model):
    po_number = models.CharField(max_length=30)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="purchase_order_deletion_logs")
    deleted_at = models.DateTimeField(auto_now_add=True)
    snapshot = models.JSONField(default=dict)

    class Meta:
        ordering = ["-deleted_at"]

    def __str__(self):
        return f"Deleted {self.po_number} by {self.deleted_by}"
