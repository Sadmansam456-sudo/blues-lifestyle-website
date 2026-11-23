from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import Sum
from django.utils import timezone

from catalog.models import resolve_price
from core.models import BusinessSettings, Channel, TimeStampedModel, check_constraint
from core.utils import money, normalise_mobile

MONEY = dict(max_digits=12, decimal_places=2, default=Decimal("0.00"))
ZERO = Decimal("0.00")


class Order(TimeStampedModel):
    """One sale on any channel. created_at is when it was entered; occurred_at is when it happened."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        DISPATCHED = "dispatched", "Dispatched"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    order_number = models.CharField(max_length=20, unique=True, null=True, blank=True, editable=False)
    channel = models.CharField(max_length=20, choices=Channel.choices)
    location = models.ForeignKey("inventory.Location", on_delete=models.PROTECT, related_name="orders",
                                 help_text="Where the sale was made, or where online stock ships from.")
    customer = models.ForeignKey("crm.Customer", null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    contact_name = models.CharField(max_length=120, blank=True)
    contact_phone = models.CharField(max_length=15, blank=True)
    sold_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="sales")
    occurred_at = models.DateTimeField(default=timezone.now, help_text="When the sale actually happened. Reports use this.")
    paper_receipt_no = models.CharField(max_length=40, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    coupon = models.ForeignKey("catalog.Coupon", null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    subtotal_ex_vat = models.DecimalField(**MONEY)
    discount_total = models.DecimalField(**MONEY)
    vat_total = models.DecimalField(**MONEY)
    delivery_charge = models.DecimalField(**MONEY)
    packing_cost = models.DecimalField(**MONEY, help_text="Manual. Included in the order total and in event profit.")
    other_fees = models.DecimalField(**MONEY, help_text="Manual. Bags, extras, anything that is not product cost.")
    coupon_discount = models.DecimalField(**MONEY)
    grand_total = models.DecimalField(**MONEY)
    notes = models.TextField(blank=True)

    class Meta:
        indexes = [models.Index(fields=["occurred_at"]), models.Index(fields=["channel", "occurred_at"])]

    @property
    def entered_at(self):
        return self.created_at

    def save(self, *args, **kwargs):
        creating = self._state.adding
        if self.contact_phone:
            self.contact_phone = normalise_mobile(self.contact_phone)
        super().save(*args, **kwargs)
        if creating and not self.order_number:
            self.order_number = f"{self.channel[:2].upper()}-{self.pk:06d}"
            super().save(update_fields=["order_number"])
        self._tag_first_location()

    def _tag_first_location(self):
        """A customer's first sale location is how pop-up 'new customer' lists are built."""
        if not self.customer_id or not self.location_id:
            return
        from crm.models import Customer
        Customer.objects.filter(pk=self.customer_id, first_seen_location__isnull=True).update(
            first_seen_location_id=self.location_id
        )

    def recalculate(self, save=True):
        """Totals from the items. Coupon VAT treatment still to confirm (coupons are planned for v1.1)."""
        items = list(self.items.all())
        self.subtotal_ex_vat = sum((i.line_subtotal for i in items), ZERO)
        self.vat_total = sum((i.vat_amount for i in items), ZERO)
        self.discount_total = sum((i.discount_amount for i in items), ZERO)
        self.grand_total = money(
            self.subtotal_ex_vat + self.vat_total + self.delivery_charge
            + self.packing_cost + self.other_fees - self.coupon_discount
        )
        if save:
            self.save(update_fields=[
                "subtotal_ex_vat", "vat_total", "discount_total", "grand_total", "updated_at",
            ])

    def __str__(self):
        return self.order_number or f"Order {self.pk}"


class OrderItem(models.Model):
    """Prices, cost and VAT are copied here at the time of sale and never change."""
    def __str__(self):
        return f"{self.variant} x {self.quantity}"
    class Approval(models.TextChoices):
        NOT_REQUIRED = "not_required", "Not required"
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        NOT_APPROVED = "not_approved", "Not approved"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey("catalog.ProductVariant", on_delete=models.PROTECT, related_name="order_items")
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    list_price = models.DecimalField(max_digits=12, decimal_places=2, help_text="Standard list price, excl. VAT.")
    expected_price = models.DecimalField(max_digits=12, decimal_places=2,
                                         help_text="List price after any sale/clearance/event rule.")
    unit_price = models.DecimalField(max_digits=12, decimal_places=2, help_text="Price actually charged, excl. VAT.")
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2)
    vat_rate = models.DecimalField(max_digits=5, decimal_places=2)
    vat_amount = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO, editable=False)
    price_rule = models.ForeignKey("catalog.PriceRule", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    discount_reason = models.CharField(max_length=255, blank=True)
    approval_status = models.CharField(max_length=14, choices=Approval.choices, default=Approval.NOT_REQUIRED)
    high_discount_flag = models.BooleanField(default=False)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["approval_status"])]
        constraints = [check_constraint(models.Q(quantity__gte=1), "orderitem_quantity_min_1")]

    @classmethod
    def from_variant(cls, order, variant, quantity, unit_price=None, discount_reason=""):
        """Unsaved item with every snapshot filled in. Staff may pass any unit_price."""
        expected, rule = resolve_price(variant, channel=order.channel, location=order.location, at=order.occurred_at)
        return cls(
            order=order, variant=variant, quantity=quantity, list_price=variant.list_price,
            expected_price=expected, unit_price=expected if unit_price is None else Decimal(str(unit_price)),
            unit_cost=variant.cost_price, vat_rate=variant.product.vat_rate,
            price_rule=rule, discount_reason=discount_reason,
        )

    @property
    def line_subtotal(self):
        return money(self.unit_price * self.quantity)

    @property
    def discount_amount(self):
        """Gap to the standard list price (what the Owner's price-difference report shows)."""
        return money(max(self.list_price - self.unit_price, ZERO) * self.quantity)

    @property
    def discount_percent(self):
        if not self.list_price:
            return Decimal("0")
        return (self.list_price - self.unit_price) / self.list_price * Decimal("100")

    @property
    def is_below_cost(self):
        return self.unit_price < self.unit_cost

    def _apply_rules(self):
        self.vat_amount = money(self.unit_price * self.quantity * self.vat_rate / Decimal("100"))
        if not self._state.adding:
            return
        # Only a price the staff member lowered below what the rules expected needs review.
        staff_lowered = self.unit_price < self.expected_price
        if self.is_below_cost and staff_lowered:
            self.approval_status = self.Approval.PENDING
        threshold = BusinessSettings.load().high_discount_percent
        self.high_discount_flag = staff_lowered and self.discount_percent > threshold

    def save(self, *args, **kwargs):
        self._apply_rules()
        super().save(*args, **kwargs)

    def decide(self, user, approved):
        """Owner approves or rejects a below-cost sale."""
        if not user.can_approve_discounts:
            raise PermissionError("Only the Owner can approve discounts.")
        self.approval_status = self.Approval.APPROVED if approved else self.Approval.NOT_APPROVED
        self.approved_by = user
        self.approved_at = timezone.now()
        self.save(update_fields=["approval_status", "approved_by", "approved_at"])


class Payment(TimeStampedModel):
    def __str__(self):
        return f"{self.get_method_display()} {self.amount} ({self.get_status_display()})"
    class Method(models.TextChoices):
        BKASH = "bkash", "bKash"
        COD = "cod", "Cash on delivery"
        CASH = "cash", "Cash (in store)"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        REFUNDED = "refunded", "Refunded"

    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="payments")
    method = models.CharField(max_length=10, choices=Method.choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    bkash_payment_id = models.CharField(max_length=64, blank=True)
    bkash_trx_id = models.CharField(max_length=64, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["bkash_trx_id"], condition=~models.Q(bkash_trx_id=""),
                                               name="uniq_bkash_trx_id")]


class PathaoCity(models.Model):
    pathao_id = models.PositiveIntegerField(unique=True)
    name = models.CharField(max_length=80)
    def __str__(self):
        return self.name
    class Meta:
        verbose_name_plural = "Pathao cities"


class PathaoZone(models.Model):
    pathao_id = models.PositiveIntegerField(unique=True)
    city = models.ForeignKey(PathaoCity, on_delete=models.CASCADE, related_name="zones")
    name = models.CharField(max_length=80)
    def __str__(self):
        return self.name

class PathaoArea(models.Model):
    pathao_id = models.PositiveIntegerField(unique=True)
    zone = models.ForeignKey(PathaoZone, on_delete=models.CASCADE, related_name="areas")
    name = models.CharField(max_length=80)
    def __str__(self):
        return self.name

class Delivery(TimeStampedModel):
    def __str__(self):
        return f"Delivery for {self.order}"
    class Status(models.TextChoices):
        NOT_BOOKED = "not_booked", "Not booked"
        BOOKED = "booked", "Booked with courier"
        IN_TRANSIT = "in_transit", "In transit"
        DELIVERED = "delivered", "Delivered"
        RETURNED = "returned", "Returned to us"
        CANCELLED = "cancelled", "Cancelled"

    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name="delivery")
    courier = models.CharField(max_length=20, default="pathao")
    recipient_name = models.CharField(max_length=120)
    recipient_phone = models.CharField(max_length=15)
    address_line = models.CharField(max_length=255)
    pathao_city_id = models.PositiveIntegerField(null=True, blank=True)
    pathao_zone_id = models.PositiveIntegerField(null=True, blank=True)
    pathao_area_id = models.PositiveIntegerField(null=True, blank=True)
    charge = models.DecimalField(**MONEY)
    consignment_id = models.CharField(max_length=64, blank=True, help_text="Entered by hand in v1.")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.NOT_BOOKED)
    cod_amount_to_collect = models.DecimalField(**MONEY)
    cod_cash_received = models.DecimalField(**MONEY, help_text="Reconcile against Pathao payouts.")
    cod_received_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name_plural = "deliveries"


class SalesReturn(TimeStampedModel):
    def __str__(self):
        return f"Return for {self.order}"
    class RefundMethod(models.TextChoices):
        NONE = "none", "No refund"
        CASH = "cash", "Cash"
        BKASH = "bkash", "bKash"

    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="returns")
    reason = models.CharField(max_length=255)
    refund_method = models.CharField(max_length=10, choices=RefundMethod.choices, default=RefundMethod.NONE)
    refund_amount = models.DecimalField(**MONEY)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    note = models.TextField(blank=True)


class ReturnItem(models.Model):
    """Partial returns are fine: any quantity up to what was bought and not yet returned."""
    def __str__(self):
        return f"{self.order_item.variant} x {self.quantity} ({self.get_condition_display()})"
    class Condition(models.TextChoices):
        RESELLABLE = "resellable", "Resellable"
        DAMAGED = "damaged", "Damaged / unsellable"

    sales_return = models.ForeignKey(SalesReturn, on_delete=models.CASCADE, related_name="items")
    order_item = models.ForeignKey(OrderItem, on_delete=models.PROTECT, related_name="return_items")
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    condition = models.CharField(max_length=12, choices=Condition.choices)

    def clean(self):
        already = (ReturnItem.objects.filter(order_item=self.order_item).exclude(pk=self.pk)
                   .aggregate(n=Sum("quantity"))["n"] or 0)
        if self.quantity + already > self.order_item.quantity:
            raise ValidationError("Cannot return more than was bought.")


class CouponRedemption(models.Model):
    coupon = models.ForeignKey("catalog.Coupon", on_delete=models.PROTECT, related_name="redemptions")
    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name="coupon_redemption")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return f"{self.coupon} on {self.order}"

class InvoiceCounter(models.Model):
    name = models.CharField(max_length=20, unique=True, default="main")
    last_number = models.PositiveIntegerField(default=0)
    def __str__(self):
        return f"{self.name}: {self.last_number}"

class Invoice(models.Model):
    """Unbroken serial numbers. Cancel an invoice, never delete it. Field list may change once the VAT consultant confirms the Mushak 6.3 format."""

    order = models.OneToOneField(Order, on_delete=models.PROTECT, related_name="invoice")
    serial_number = models.PositiveIntegerField(unique=True)
    issued_at = models.DateTimeField(default=timezone.now)
    business_name = models.CharField(max_length=120)
    business_bin = models.CharField(max_length=30, blank=True)
    customer_name = models.CharField(max_length=120, blank=True)
    customer_phone = models.CharField(max_length=15, blank=True)
    customer_address = models.CharField(max_length=255, blank=True)
    subtotal_ex_vat = models.DecimalField(max_digits=12, decimal_places=2)
    vat_total = models.DecimalField(max_digits=12, decimal_places=2)
    delivery_charge = models.DecimalField(max_digits=12, decimal_places=2)
    packing_cost = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    other_fees = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    grand_total = models.DecimalField(max_digits=12, decimal_places=2)
    is_cancelled = models.BooleanField(default=False)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=255, blank=True)
    def __str__(self):
        return f"Invoice {self.serial_number}"
    @classmethod
    @transaction.atomic
    def issue(cls, order):
        counter, _ = InvoiceCounter.objects.select_for_update().get_or_create(name="main")
        counter.last_number += 1
        counter.save(update_fields=["last_number"])
        biz = BusinessSettings.load()
        delivery = getattr(order, "delivery", None)
        return cls.objects.create(
            order=order, serial_number=counter.last_number,
            business_name=biz.business_name, business_bin=biz.bin_number,
            customer_name=order.contact_name or (order.customer.name if order.customer else ""),
            customer_phone=order.contact_phone or (order.customer.mobile if order.customer else ""),
            customer_address=delivery.address_line if delivery else "",
            subtotal_ex_vat=order.subtotal_ex_vat, vat_total=order.vat_total,
            delivery_charge=order.delivery_charge, packing_cost=order.packing_cost,
            other_fees=order.other_fees, grand_total=order.grand_total,
        )

    def delete(self, *args, **kwargs):
        raise PermissionError("Invoices cannot be deleted. Cancel them instead.")
