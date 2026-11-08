"""Tell the Owner when a sale is saved below cost. The sale itself is not blocked."""
from django.core.mail import send_mail
from django.db.models.signals import post_save
from django.dispatch import receiver

from core.models import BusinessSettings, OwnerNotification

from .models import OrderItem


@receiver(post_save, sender=OrderItem)
def notify_owner_of_below_cost(sender, instance, created, **kwargs):
    if not created or instance.approval_status != OrderItem.Approval.PENDING:
        return
    order = instance.order
    message = (
        f"{instance.variant.sku} sold at {instance.unit_price} (cost {instance.unit_cost}) "
        f"on {order.order_number or order.pk}. Waiting for your decision."
    )
    OwnerNotification.objects.create(
        kind=OwnerNotification.Kind.BELOW_COST, order_item=instance, message=message,
    )
    email = BusinessSettings.load().owner_alert_email
    if not email:
        return
    try:
        send_mail(
            subject=f"Below-cost sale needs a decision ({instance.variant.sku})",
            message=message,
            from_email=None,
            recipient_list=[email],
            fail_silently=True,
        )
    except Exception:
        # A mail problem must not roll back the sale. The in-app notification is already saved.
        return