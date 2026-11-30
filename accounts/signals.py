from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import User
from .roles import sync_user


@receiver(post_save, sender=User)
def keep_role_in_sync(sender, instance, **kwargs):
    """Whenever a user is saved, their group and admin access follow their role."""
    sync_user(instance)
