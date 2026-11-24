"""
Normalise every Customer.mobile to the canonical +8801XXXXXXXXX form.

Usage:
    python manage.py fix_customer_mobiles          # dry-run
    python manage.py fix_customer_mobiles --apply  # write changes
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from core.utils import normalise_mobile
from crm.models import Customer


class Command(BaseCommand):
    help = "Normalise Customer.mobile values to +8801XXXXXXXXX"

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Actually save the changes (default is dry-run)",
        )

    def handle(self, *args, **options):
        apply = options["apply"]
        fixed = 0
        skipped = 0
        errors = []

        qs = Customer.objects.all().order_by("pk")
        self.stdout.write(f"Checking {qs.count()} customer(s)…")

        for customer in qs.iterator():
            raw = customer.mobile or ""
            try:
                normalised = normalise_mobile(raw)
            except ValueError as exc:
                errors.append((customer.pk, raw, str(exc)))
                continue

            if normalised == raw:
                skipped += 1
                continue

            self.stdout.write(
                f"  pk={customer.pk}: {raw!r}  →  {normalised!r}"
            )
            if apply:
                # Bypass model.save() so we don't re-normalise twice;
                # we already have the canonical value.
                Customer.objects.filter(pk=customer.pk).update(mobile=normalised)
            fixed += 1

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS(f"Would fix / fixed : {fixed}"))
        self.stdout.write(f"Already correct  : {skipped}")

        if errors:
            self.stdout.write(self.style.ERROR(f"Unfixable ({len(errors)}):"))
            for pk, raw, msg in errors:
                self.stdout.write(f"  pk={pk}: {raw!r} — {msg}")

        if fixed and not apply:
            self.stdout.write(
                self.style.WARNING(
                    "\nDry-run only. Re-run with --apply to write changes."
                )
            )