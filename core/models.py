"""Shared building blocks used by every app."""
from decimal import Decimal

from django.conf import settings
from django.db import models


class Channel(models.TextChoices):
    IN_STORE = "in_store", "In-store"
    ONLINE = "online", "Online"
    POPUP = "popup", "Pop-up event"


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class ActiveModel(TimeStampedModel):
    """Soft delete: deactivate records instead of deleting them."""

    is_active = models.BooleanField(default=True)

    class Meta:
        abstract = True


class BusinessSettings(models.Model):
    """One row of business-wide settings (always pk=1)."""

    business_name = models.CharField(max_length=120, default="My Business")
    bin_number = models.CharField("VAT BIN", max_length=30, blank=True)
    address = models.TextField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    owner_alert_email = models.EmailField(blank=True)
    high_discount_percent = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("40.00"),
        help_text="Discounts above this % of list price are flagged for the Owner.",
    )
    default_vat_rate = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("15.00"),
        help_text="Starting VAT % for new products. Confirm with your VAT consultant.",
    )
    delivery_charge_inside_dhaka = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0"))
    delivery_charge_outside_dhaka = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0"))

    class Meta:
        verbose_name_plural = "business settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return self.business_name


class AuditLog(models.Model):
    """Who changed what and when. Written by code, never edited."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                             on_delete=models.SET_NULL, related_name="+")
    action = models.CharField(max_length=40)
    model_label = models.CharField(max_length=80)
    object_id = models.CharField(max_length=40)
    changes = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.action} {self.model_label} #{self.object_id}"

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["model_label", "object_id"])]


class ImportLog(models.Model):
    """One row per spreadsheet or image import (who, when, result)."""
    def __str__(self):
        return f"{self.get_kind_display()} {self.filename}"
    class Kind(models.TextChoices):
        PRODUCTS = "products", "Products and variants"
        STOCK = "stock", "Opening stock"
        CUSTOMERS = "customers", "Customers"
        IMAGES = "images", "Product images"

    kind = models.CharField(max_length=20, choices=Kind.choices)
    filename = models.CharField(max_length=255)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    rows_ok = models.PositiveIntegerField(default=0)
    rows_failed = models.PositiveIntegerField(default=0)
    committed = models.BooleanField(default=False, help_text="False = preview only, nothing saved.")
    report = models.JSONField(default=list, blank=True, help_text="Row-level errors and warnings.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class OwnerNotification(models.Model):
    """In-app alert for the Owner. Email is sent as well when owner_alert_email is set."""
    def __str__(self):
        return self.message
    
    class Kind(models.TextChoices):
        BELOW_COST = "below_cost", "Sale below cost"

    kind = models.CharField(max_length=20, choices=Kind.choices)
    order_item = models.ForeignKey(
        "sales.OrderItem", null=True, blank=True, on_delete=models.CASCADE, related_name="owner_notifications"
    )
    message = models.CharField(max_length=255)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["is_read", "created_at"])]

    def __str__(self):
        return self.message


def check_constraint(condition, name):
    """CheckConstraint that works on Django 4.2 to 6.x (the argument was renamed)."""
    try:
        return models.CheckConstraint(condition=condition, name=name)
    except TypeError:
        return models.CheckConstraint(check=condition, name=name)
