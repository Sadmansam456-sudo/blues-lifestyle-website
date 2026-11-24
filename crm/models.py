from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Count, F, Q, Sum, Value
from django.db.models.functions import Coalesce

from core.models import TimeStampedModel
from core.utils import normalise_mobile


class CustomerQuerySet(models.QuerySet):
    def with_stats(self):
        """Adds order_count and total_spent, calculated from orders (never typed in)."""
        counted = ~Q(orders__status="cancelled")
        return self.annotate(
            order_count=Count("orders", filter=counted, distinct=True),
            total_spent=Coalesce(
                Sum("orders__grand_total", filter=counted),
                Value(Decimal("0.00")),
                output_field=models.DecimalField(max_digits=14, decimal_places=2),
            ),
        )

    def bought_at(self, location):
        """Everyone who bought at this location, e.g. a pop-up event (phone list)."""
        return self.filter(orders__location=location).distinct()

    def new_at(self, location):
        """Customers whose very first purchase was at this location."""
        return self.filter(first_seen_location=location)


class Customer(TimeStampedModel):
    """Identified by normalised mobile number. Walk-in sales can have no customer."""

    mobile = models.CharField(max_length=15, unique=True)
    name = models.CharField(max_length=120, blank=True)
    email = models.EmailField(blank=True)
    first_seen_location = models.ForeignKey("inventory.Location", null=True, blank=True,
                                            on_delete=models.SET_NULL, related_name="+")
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="customer_profile",
                                help_text="Optional login, added later.")

    objects = CustomerQuerySet.as_manager()

    def clean(self):
        try:
            self.mobile = normalise_mobile(self.mobile)
        except ValueError as exc:
            raise ValidationError({"mobile": str(exc)})

    def save(self, *args, **kwargs):
        self.mobile = normalise_mobile(self.mobile)
        super().save(*args, **kwargs)

    def preferences(self, top=3):
        """Most-bought sizes, colors and categories, from order history."""
        from sales.models import OrderItem

        items = OrderItem.objects.filter(order__customer=self).exclude(order__status="cancelled")

        def top_by(field):
            return list(items.values(label=F(field)).annotate(qty=Sum("quantity")).order_by("-qty")[:top])

        return {
            "sizes": top_by("variant__size__label"),
            "colors": top_by("variant__color__label"),
            "categories": top_by("variant__product__category__name"),
        }

    def __str__(self):
        return f"{self.name or 'Customer'} {self.mobile}"


class CustomerAddress(TimeStampedModel):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="addresses")
    label = models.CharField(max_length=40, blank=True)
    address_line = models.CharField(max_length=255)
    pathao_city_id = models.PositiveIntegerField(null=True, blank=True)
    pathao_zone_id = models.PositiveIntegerField(null=True, blank=True)
    pathao_area_id = models.PositiveIntegerField(null=True, blank=True)
    is_default = models.BooleanField(default=False)
    def __str__(self):
        return f"{self.customer}: {self.address_line}"
    class Meta:
        verbose_name_plural = "customer addresses"
