"""SKU = first 3 letters of supplier, product name, style, color, and size."""
import re


def three(value):
    letters = re.sub(r"[^A-Za-z0-9]", "", value or "").upper()
    return (letters[:3] or "XXX")


def style_source(product):
    if product.style_keyword:
        return product.style_keyword
    description = (product.description or "").strip()
    if description:
        return description.split()[0]
    return product.product_code or ""


def build_sku(variant):
    product = variant.product
    parts = [
        three(product.supplier.code),
        three(product.name),
        three(style_source(product)),
        three(variant.color.label or variant.color.code),
        three(variant.size.label or variant.size.code),
    ]
    return "-".join(parts)
