"""Load opening data from a CSV file.

Examples:
  python manage.py import_csv suppliers suppliers.csv
  python manage.py import_csv products products.csv
  python manage.py import_csv variants variants.csv

The first row must be the header. See docs/CSV_IMPORT.md.
"""
import csv
from decimal import Decimal, InvalidOperation

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


def _open(path):
    return open(path, newline="", encoding="utf-8-sig")


def _dec(value, default="0"):
    text = (value or "").strip() or default
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise CommandError(f"Not a number: {value}") from exc


class Command(BaseCommand):
    help = "Import suppliers, categories, sizes, colours, locations, products, variants, or customers from CSV."

    def add_arguments(self, parser):
        parser.add_argument("kind", choices=[
            "suppliers", "categories", "sizes", "colors", "locations", "products", "variants", "customers",
        ])
        parser.add_argument("path")

    @transaction.atomic
    def handle(self, *args, **options):
        kind = options["kind"]
        with _open(options["path"]) as handle:
            rows = list(csv.DictReader(handle))
        if not rows:
            raise CommandError("The CSV has no data rows.")
        count = getattr(self, f"_import_{kind}")(rows)
        self.stdout.write(self.style.SUCCESS(f"Imported {count} {kind}."))

    def _cell(self, row, *names):
        for name in names:
            if name in row and row[name] is not None:
                return str(row[name]).strip()
        return ""

    def _import_suppliers(self, rows):
        from catalog.models import Supplier
        n = 0
        for row in rows:
            code = self._cell(row, "code").upper()
            if not code:
                continue
            Supplier.objects.update_or_create(
                code=code,
                defaults={"name": self._cell(row, "name") or code, "phone": self._cell(row, "phone")},
            )
            n += 1
        return n

    def _import_categories(self, rows):
        from catalog.models import Category
        n = 0
        for row in rows:
            name = self._cell(row, "name")
            if not name:
                continue
            Category.objects.get_or_create(name=name)
            n += 1
        return n

    def _import_sizes(self, rows):
        from catalog.models import Size
        n = 0
        for row in rows:
            code = self._cell(row, "code").upper()
            if not code:
                continue
            Size.objects.update_or_create(
                code=code,
                defaults={"label": self._cell(row, "label") or code, "sort_order": int(self._cell(row, "sort_order") or 0)},
            )
            n += 1
        return n

    def _import_colors(self, rows):
        from catalog.models import Color
        n = 0
        for row in rows:
            code = self._cell(row, "code").upper()
            if not code:
                continue
            Color.objects.update_or_create(
                code=code,
                defaults={"label": self._cell(row, "label") or code, "hex_value": self._cell(row, "hex_value")},
            )
            n += 1
        return n

    def _import_locations(self, rows):
        from inventory.models import Location
        n = 0
        for row in rows:
            code = self._cell(row, "code").upper()
            if not code:
                continue
            kind = (self._cell(row, "location_type", "type") or "warehouse").lower()
            Location.objects.update_or_create(
                code=code,
                defaults={"name": self._cell(row, "name") or code, "location_type": kind},
            )
            n += 1
        return n

    def _import_products(self, rows):
        from catalog.models import Category, Product, Supplier
        n = 0
        for row in rows:
            supplier = Supplier.objects.get(code=self._cell(row, "supplier_code").upper())
            category, _ = Category.objects.get_or_create(name=self._cell(row, "category") or "General")
            code = self._cell(row, "product_code").upper()
            Product.objects.update_or_create(
                supplier=supplier,
                product_code=code,
                defaults={
                    "name": self._cell(row, "name") or code,
                    "category": category,
                    "description": self._cell(row, "description"),
                    "style_keyword": self._cell(row, "style_keyword", "style"),
                    "vat_rate": _dec(self._cell(row, "vat_rate"), "15"),
                    "marketing_budget": _dec(self._cell(row, "marketing_budget"), "0"),
                    "packaging_cost": _dec(self._cell(row, "packaging_cost"), "0"),
                },
            )
            n += 1
        return n

    def _import_variants(self, rows):
        from catalog.models import Color, Product, ProductVariant, Size, Supplier
        n = 0
        for row in rows:
            supplier = Supplier.objects.get(code=self._cell(row, "supplier_code").upper())
            product = Product.objects.get(supplier=supplier, product_code=self._cell(row, "product_code").upper())
            size = Size.objects.get(code=self._cell(row, "size_code").upper())
            color = Color.objects.get(code=self._cell(row, "color_code").upper())
            variant = ProductVariant.objects.filter(product=product, size=size, color=color).first()
            if variant is None:
                variant = ProductVariant(
                    product=product, size=size, color=color,
                    list_price=_dec(self._cell(row, "list_price")),
                    cost_price=_dec(self._cell(row, "cost_price")),
                )
            else:
                variant.list_price = _dec(self._cell(row, "list_price"))
                variant.cost_price = _dec(self._cell(row, "cost_price"))
            expected = f"{supplier.code}-{product.product_code}-{size.code}-{color.code}".upper()
            custom = self._cell(row, "sku").upper()
            if custom and custom != expected:
                raise CommandError(
                    f"SKU {custom} does not match {expected}. "
                    "Leave sku blank. It is built from the codes and cannot be typed."
                )
            variant.save()
            n += 1
        return n

    def _import_customers(self, rows):
        from crm.models import Customer
        n = 0
        for row in rows:
            mobile = "".join(ch for ch in self._cell(row, "mobile", "phone") if ch.isdigit())
            if mobile.startswith("880"):
                mobile = "0" + mobile[3:]
            if len(mobile) == 10 and mobile.startswith("1"):
                mobile = "0" + mobile
            if not mobile:
                continue
            Customer.objects.update_or_create(mobile=mobile, defaults={"name": self._cell(row, "name")})
            n += 1
        return n
