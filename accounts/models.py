from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Staff login. Set AUTH_USER_MODEL = "accounts.User" before the first migrate."""
    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        STORE_STAFF = "store_staff", "Store Staff"
        WAREHOUSE_STAFF = "warehouse_staff", "Warehouse Staff"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STORE_STAFF)
    phone = models.CharField(max_length=20, blank=True)
    default_location = models.ForeignKey(
        "inventory.Location", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    # --- role helpers: use these in views instead of checking role strings ---
    @property
    def is_owner(self):
        return self.role == self.Role.OWNER

    @property
    def can_sell(self):  # sell, apply discounts, process returns
        return self.role in (self.Role.OWNER, self.Role.STORE_STAFF)

    @property
    def can_move_stock(self):  # stock movements, transfers, receiving
        return self.role in (self.Role.OWNER, self.Role.WAREHOUSE_STAFF)

    @property
    def can_record_marketing_spend(self):
        return self.role in (self.Role.OWNER, self.Role.STORE_STAFF)

    @property
    def can_manage_coupons(self):
        return self.is_owner

    @property
    def can_set_budgets(self):
        return self.is_owner

    @property
    def can_approve_discounts(self):
        return self.is_owner
