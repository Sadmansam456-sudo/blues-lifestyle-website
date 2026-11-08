# SKU Naming Scheme

**Format (Locked):**

```
{SUPPLIER_CODE}-{PRODUCT_CODE}-{SIZE_CODE}-{COLOR_CODE}
```

## Examples

| SKU | Meaning |
|-----|---------|
| `RM-TS001-M-BLK` | Supplier RM → T-Shirt 001 → Medium → Black |
| `ABC-JN045-32-IND` | Supplier ABC → Jeans 045 → Size 32 → Indigo |
| `XYZ-HD012-L-GRY` | Supplier XYZ → Hoodie 012 → Large → Grey |

## Component Rules

| Part | Format | Length | Example |
|------|--------|--------|---------|
| Supplier Code | 2–4 uppercase letters | 2–4 | `RM`, `ABC`, `DFH` |
| Product Code | 2–3 letters + 3 digits | 5–6 | `TS001`, `JN045` |
| Size Code | Size name / short form | 1–3 | `M`, `32`, `XL` |
| Color Code | Exactly 3 uppercase letters | 3 | `BLK`, `NVY` |

## Standard Colour Codes

| Color | Code | Color | Code |
|-------|------|-------|------|
| Black | BLK | White | WHT |
| Grey | GRY | Navy | NVY |
| Blue | BLU | Red | RED |
| Green | GRN | Yellow | YLW |
| Beige | BGE | Brown | BRN |
| Pink | PNK | Purple | PPL |
| Orange | ORG | Maroon | MRN |
| Olive | OLV | Khaki | KHK |
| Multi/Print | MLT | | |

Supplier code is stored on the `Supplier` model and used when generating SKUs.
