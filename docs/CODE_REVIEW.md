# Code review — branch Code-1

Reviewed 11 November 2026 against frozen v1 rules.
Latest commit: `40834db` (admin for sales, models report).
`main` still holds the written requirements and the original `dj/` model pack. This branch is the runnable project and does not contain those docs yet.

## What is in good shape

- Django 5.2 project: `manage.py`, `config/`, six apps, migrations, admin registrations.
- `AUTH_USER_MODEL = "accounts.User"`, timezone `Asia/Dhaka`, media folder settings.
- Model files match the frozen v1 pack (SKU, per-product VAT, stock ledger, below-cost approval, marketing spend, purchase orders, pop-up fields, packing and other fees).
- `accounts/roles.py` plus `python manage.py setup_roles` builds Owner, Store Staff, and Warehouse Staff groups. A saved user is put in the matching group.
- Stock levels and stock movements are read-only in admin. Transfer send/receive calls the ledger services.
- Order lines cannot be edited in admin. Approve / not-approved actions call `OrderItem.decide()` and only the Owner passes `can_approve_discounts`.
- New returns in admin call `record_return()`, so stock moves through the ledger.
- Below-cost email/notification signal is still wired from `sales/apps.py`.

## Errors to fix before relying on this branch

1. **`sales/admin.py` will not import.** `Order`, `OrderItem`, `PaymentInline`, `ReturnItem`, `SalesReturn`, and `Invoice` are used but not imported. `PaymentInline` is also never defined. Starting the server after this commit raises `NameError`.
2. **`inventory/admin.py` will not import.** `StockLevel`, `StockMovement`, `StockTransfer`, and `StockTransferItemInline` are used without imports, and the inline class is not defined. Location and purchase-order admin screens from the earlier draft are missing on this version of the file.
3. **Broken package file name.** `accounts/management/commands/__init__,py` uses a comma. Rename it to `__init__.py` or `python manage.py setup_roles` can fail to be discovered.
4. **`core/__init__.py` is missing.** Add an empty file so `core` is a normal Python package.
5. **`config/urls.py` does not serve media in DEBUG.** Product images will 404 locally until this is added:

```python
from django.conf import settings
from django.conf.urls.static import static

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
```

6. **Secrets and local files are committed.** `config/settings.py` contains a live `SECRET_KEY`. `db.sqlite3`, `__pycache__/`, and `New Text Document.txt` are in the branch even though `.gitignore` lists the first two. Git ignore does not remove files that are already tracked. Rotate the secret key before any public deploy and stop committing the database.

## Not bugs, but do not treat as finished

- Orders cannot be created in admin (on purpose). The staff sales screen does not exist yet, so there is no way to record a sale from this branch.
- Store Staff can view orders, not create them. Warehouse Staff can draft transfers and purchase orders. That matches the role rules.
- Owner group does not get a Django "delete" permission on money or stock rows. Deactivate instead.
- `USE_TZ = True` is written twice in settings. Harmless.
- Coupons, price rules, and marketing spend can still be edited directly in admin. The model methods are the safe path (`set_marketing_budget`, `record_marketing_spend`). Admin does not enforce "staff cannot raise the budget" by itself.

## Suggested next code change

Fix the two admin files and the `__init__` names, run `python manage.py check`, then `python manage.py setup_roles`.
