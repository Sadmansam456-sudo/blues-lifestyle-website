"""Reset marketing totals from the spend log. Use --dry-run to look first."""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Sum

from catalog.models import MarketingSpend, Product
from inventory.models import Location


class Command(BaseCommand):
    help = "Recalculate marketing_spent (products) and event_marketing_spent (locations) from the spend log."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Show differences without changing anything.")

    @transaction.atomic
    def handle(self, *args, **options):
        dry = options["dry_run"]
        fixed = 0
        for model, field, key in ((Product, "marketing_spent", "product"), (Location, "event_marketing_spent", "location")):
            logged = MarketingSpend.objects.exclude(**{f"{key}__isnull": True}).values(key).annotate(t=Sum("amount"))
            totals = {row[key]: row["t"] for row in logged}
            for obj in model.objects.all():
                want, have = totals.get(obj.pk, Decimal("0")), getattr(obj, field)
                if have != want:
                    fixed += 1
                    self.stdout.write(f"{model.__name__} {obj.pk} ({obj}): {have} -> {want}")
                    if not dry:
                        model.objects.filter(pk=obj.pk).update(**{field: want})
        verb = "would be corrected" if dry else "corrected"
        self.stdout.write(self.style.SUCCESS(f"{fixed} total(s) {verb}."))
