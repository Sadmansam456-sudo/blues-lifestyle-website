"""Safe, explicit preview/apply for owner-edited catalog CSV files."""
import csv
from io import StringIO
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Category, Color, Product, ProductVariant, Size, Supplier

HEADERS = (
    "supplier_code", "product_code", "name", "category", "description", "style_keyword",
    "marketing_budget", "packaging_cost", "default_list_price", "default_cost_price",
    "size_code", "color_code", "list_price", "cost_price", "is_active",
)
MAX_ROWS = 10000


def _decimal(value, label, errors, line):
    value = (value or "").strip()
    if not value:
        return None
    try:
        amount = Decimal(value)
    except InvalidOperation:
        errors.append(f"Row {line}: {label} must be a decimal number.")
        return None
    if amount < 0:
        errors.append(f"Row {line}: {label} cannot be negative.")
        return None
    return amount


def parse_catalog_csv(file_obj):
    file_obj.seek(0)
    try:
        text = file_obj.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        return [], ["CSV must be UTF-8 encoded."]
    reader = csv.DictReader(StringIO(text))
    if tuple(reader.fieldnames or ()) != HEADERS:
        return [], ["CSV headers do not match the exported catalog template."]
    rows, errors = [], []
    for line, raw in enumerate(reader, start=2):
        if line > MAX_ROWS + 1:
            errors.append(f"CSV is limited to {MAX_ROWS} data rows.")
            break
        row = {key: (raw.get(key) or "").strip() for key in HEADERS}
        if not any(row.values()):
            continue
        if not row["supplier_code"] or not row["product_code"] or not row["name"] or not row["category"]:
            errors.append(f"Row {line}: supplier_code, product_code, name, and category are required.")
            continue
        row["supplier_code"] = row["supplier_code"].upper()
        row["product_code"] = row["product_code"].upper()
        row["size_code"] = row["size_code"].upper()
        row["color_code"] = row["color_code"].upper()
        for name in ("marketing_budget", "packaging_cost", "default_list_price", "default_cost_price", "list_price", "cost_price"):
            row[name] = _decimal(row[name], name, errors, line)
        if bool(row["size_code"]) != bool(row["color_code"]):
            errors.append(f"Row {line}: size_code and color_code must both be present or both blank.")
        row["line"] = line
        rows.append(row)
    # Repeated product rows must agree on shared product attributes and shared prices.
    grouped = {}
    shared_keys = ("name", "category", "description", "style_keyword", "marketing_budget", "packaging_cost",
                   "default_list_price", "default_cost_price")
    for row in rows:
        key = (row["supplier_code"], row["product_code"])
        previous = grouped.setdefault(key, row)
        for field in shared_keys:
            if previous[field] != row[field]:
                errors.append(f"Rows for {key[1]} disagree on shared field {field} (row {row['line']}).")
                break
        if row["list_price"] is not None and row["default_list_price"] is not None and row["list_price"] != row["default_list_price"]:
            errors.append(f"Row {row['line']}: variant list_price must equal the product default_list_price.")
        if row["cost_price"] is not None and row["default_cost_price"] is not None and row["cost_price"] != row["default_cost_price"]:
            errors.append(f"Row {row['line']}: variant cost_price must equal the product default_cost_price.")
    return rows, errors


def preview_catalog_csv(file_obj):
    rows, errors = parse_catalog_csv(file_obj)
    if errors:
        return {"ok": False, "rows": len(rows), "products": 0, "variants": 0, "errors": errors}
    products = {(r["supplier_code"], r["product_code"]) for r in rows}
    variants = {(r["supplier_code"], r["product_code"], r["size_code"], r["color_code"])
                for r in rows if r["size_code"] and r["color_code"]}
    refs = []
    for row in rows:
        if not Supplier.objects.filter(code=row["supplier_code"]).exists():
            refs.append(f"Row {row['line']}: unknown supplier {row['supplier_code']}.")
        if row["size_code"] and not Size.objects.filter(code=row["size_code"]).exists():
            refs.append(f"Row {row['line']}: unknown size {row['size_code']}.")
        if row["color_code"] and not Color.objects.filter(code=row["color_code"]).exists():
            refs.append(f"Row {row['line']}: unknown color {row['color_code']}.")
    return {"ok": not refs, "rows": len(rows), "products": len(products), "variants": len(variants), "errors": refs}


@transaction.atomic
def apply_catalog_csv(file_obj):
    rows, errors = parse_catalog_csv(file_obj)
    if errors:
        raise ValidationError(errors)
    preview = preview_catalog_csv(file_obj)
    if not preview["ok"]:
        raise ValidationError(preview["errors"])
    changed_products, changed_variants = 0, 0
    seen_products, seen_variants = set(), set()
    for row in rows:
        supplier = Supplier.objects.get(code=row["supplier_code"])
        category, _ = Category.objects.get_or_create(name=row["category"])
        product_key = (supplier.pk, row["product_code"])
        product_defaults = {
            "name": row["name"], "category": category,
            "description": row["description"], "style_keyword": row["style_keyword"],
            "default_list_price": row["default_list_price"] or Decimal("0"),
            "default_cost_price": row["default_cost_price"] or Decimal("0"),
        }
        for field in ("marketing_budget", "packaging_cost"):
            if row[field] is not None:
                product_defaults[field] = row[field]
        product, created = Product.objects.get_or_create(
            supplier=supplier, product_code=row["product_code"], defaults=product_defaults,
        )
        if not created and product_key not in seen_products:
            for field, value in product_defaults.items():
                setattr(product, field, value)
            product.save()
        seen_products.add(product_key)
        changed_products += int(created)
        if row["size_code"] and row["color_code"]:
            size = Size.objects.get(code=row["size_code"])
            color = Color.objects.get(code=row["color_code"])
            variant_key = (product.pk, size.pk, color.pk)
            if variant_key in seen_variants:
                continue
            variant, created_variant = ProductVariant.objects.get_or_create(
                product=product, size=size, color=color,
                defaults={"list_price": product.default_list_price, "cost_price": product.default_cost_price},
            )
            if not created_variant:
                variant.list_price = product.default_list_price
                variant.cost_price = product.default_cost_price
                if row["is_active"]:
                    variant.is_active = row["is_active"].lower() in ("1", "true", "yes", "active")
                variant.save()
            seen_variants.add(variant_key)
            changed_variants += int(created_variant)
    return {"products_created": changed_products, "variants_created": changed_variants,
            "products_seen": len(seen_products), "variants_seen": len(seen_variants)}
