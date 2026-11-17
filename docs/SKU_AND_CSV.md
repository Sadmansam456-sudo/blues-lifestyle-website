# SKU and CSV import

## SKU

Each variant gets a code from the first 3 letters or digits of:

1. Supplier code
2. Product name
3. Style keyword (or the first word of the description, or the product code)
4. Colour label
5. Size label

Size is included so Medium and Large of the same colour do not share one SKU.

Example: supplier `BLU`, name `Lifestyle Tee`, style `Slim`, colour `Black`, size `Medium`

`BLU-LIF-SLI-BLA-MED`

The code is filled in when the variant is saved. Staff cannot type over it.

If that code is already used by another variant, saving is refused. The **owner** then opens that variant and types a different SKU. That sets `sku_overridden`, and later edits of the product name will not replace it.

After you pull this change, rebuild SKUs you already entered:

```powershell
python manage.py migrate
python manage.py shell
```

```python
from catalog.models import ProductVariant
for v in ProductVariant.objects.filter(sku_overridden=False):
    v.save()
exit()
```

## CSV import

Put files outside Git. Header row required. Then:

```powershell
python manage.py import_csv suppliers suppliers.csv
python manage.py import_csv categories categories.csv
python manage.py import_csv sizes sizes.csv
python manage.py import_csv colors colors.csv
python manage.py import_csv locations locations.csv
python manage.py import_csv products products.csv
python manage.py import_csv variants variants.csv
python manage.py import_csv customers customers.csv
```

Import in that order. Variants need the supplier, product, size, and colour to exist already.

| File | Columns |
|---|---|
| suppliers | code, name, phone |
| categories | name |
| sizes | code, label, sort_order |
| colors | code, label, hex_value |
| locations | code, name, location_type (`outlet`, `warehouse`, or `popup`) |
| products | supplier_code, product_code, name, category, description, style_keyword, vat_rate, marketing_budget |
| variants | supplier_code, product_code, size_code, color_code, list_price, cost_price, sku |
| customers | mobile, name |

Leave `sku` blank to auto-build it. Fill `sku` only when the auto code would clash.

Customer mobiles are normalised toward `01XXXXXXXXX`.

This import does **not** load stock. Stock still goes in through a purchase order and **Receive remaining quantities into stock**.
