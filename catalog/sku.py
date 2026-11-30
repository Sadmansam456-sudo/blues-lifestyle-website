"""SKU = SUPPLIER-PRODUCT-SIZE-COLOR, for example RM-TS001-M-BLK.

The code is set once, when the variant is created. It does not change if a
label is edited later. The four codes themselves cannot change once a variant
uses them.
"""


def build_sku(variant):
    product = variant.product
    return (
        f"{product.supplier.code}-{product.product_code}-"
        f"{variant.size.code}-{variant.color.code}"
    ).upper()
