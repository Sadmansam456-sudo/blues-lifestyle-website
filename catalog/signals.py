from decimal import Decimal

from django.db.models import Sum
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import MarketingSpend, Product


def _total(**flt):
    return MarketingSpend.objects.filter(**flt).aggregate(t=Sum("amount"))["t"] or Decimal("0")


@receiver([post_save, post_delete], sender=MarketingSpend)
def refresh_marketing_totals(sender, instance, **kwargs):
    """The spend log is the truth: after any change, reset the totals from it."""
    from inventory.models import Location

    if instance.product_id:
        Product.objects.filter(pk=instance.product_id).update(marketing_spent=_total(product_id=instance.product_id))
    if instance.location_id:
        Location.objects.filter(pk=instance.location_id).update(event_marketing_spent=_total(location_id=instance.location_id))
