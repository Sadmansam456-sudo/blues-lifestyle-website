"""Create the Owner, Store Staff and Warehouse Staff groups. Safe to run again."""
from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.roles import ROLE_PERMISSIONS, sync_user

PROJECT_APPS = {"core", "accounts", "catalog", "inventory", "sales", "crm"}


class Command(BaseCommand):
    help = "Create the role groups with their permissions, then sync every user to their role's group."

    @transaction.atomic
    def handle(self, *args, **options):
        labels = {m._meta.label_lower for m in apps.get_models() if m._meta.app_label in PROJECT_APPS}
        available = {
            (p.content_type.app_label, p.codename): p
            for p in Permission.objects.filter(content_type__app_label__in=PROJECT_APPS).select_related("content_type")
        }
        warnings = 0
        for group_name, spec in ROLE_PERMISSIONS.items():
            wanted = set()
            for label, actions in spec.items():
                targets = sorted(labels) if label == "*" else [label]
                for target in targets:
                    if target not in labels:
                        self.stdout.write(self.style.WARNING(f"[{group_name}] unknown model skipped: {target}"))
                        warnings += 1
                        continue
                    app_label, model = target.split(".")
                    for action in actions.split():
                        wanted.add((app_label, f"{action}_{model}"))
            perms = []
            for key in sorted(wanted):
                if key in available:
                    perms.append(available[key])
                else:
                    self.stdout.write(self.style.WARNING(f"[{group_name}] missing permission {key[0]}.{key[1]} (run migrate first?)"))
                    warnings += 1
            group, _ = Group.objects.get_or_create(name=group_name)
            group.permissions.set(perms)  # exact sync: stale permissions are removed
            self.stdout.write(f"{group_name}: {len(perms)} permissions")
        User = get_user_model()
        users = list(User.objects.all())
        for user in users:
            sync_user(user)
        self.stdout.write(self.style.SUCCESS(f"Done. {len(users)} user(s) synced, {warnings} warning(s)."))

