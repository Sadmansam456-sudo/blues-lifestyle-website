# SKU and CSV import

## SKU

Each variant gets one code, built once from four codes:

`SUPPLIER-PRODUCT-SIZE-COLOR`

Example: supplier `RM`, product `TS001`, size `M`, colour `BLK`

`RM-TS001-M-BLK`

Labels (Medium, Black, the product name) are not part of the SKU. A style keyword is a note only.

The SKU is filled in when the variant is first saved. It does not change after that, and staff cannot type over it.

Once a variant exists, these cannot change either:

- the supplier code
- the product code, and which supplier the product belongs to
- the size code
- the colour code

Labels, prices, and the style note can still change.

A SKU that was typed by hand before this rule (`sku_overridden`) is left as it is. New variants do not use that flag.

After you pull, apply the migration. It rewrites SKUs that were not typed by hand into the four-code form:

```powershell
python manage.py migrate
```

## CSV import

Put files outside Git. Header row required. Save the file as CSV UTF-8 so a mobile number keeps its leading zero. Then:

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
| products | supplier_code, product_code, name, category, description, style_keyword, vat_rate, marketing_budget, packaging_cost |
| variants | supplier_code, product_code, size_code, color_code, list_price, cost_price, sku |
| customers | mobile, name |

Leave `sku` blank. If you fill it, it must already equal `SUPPLIER-PRODUCT-SIZE-COLOR`, or the row is refused.

`packaging_cost` is the business packaging expense per unit sold; it is not charged separately to customers. Leave it blank or `0` when none.

Customer mobiles are normalised toward `01XXXXXXXXX`.

This import does **not** load stock. Stock still goes in through a purchase order and **Receive remaining quantities into stock**.

Importing the same codes again updates names and prices. It does not change a code that is already used in a SKU, and it does not change an existing SKU.
