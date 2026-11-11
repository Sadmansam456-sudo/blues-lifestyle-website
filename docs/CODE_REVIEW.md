# Code review — branch Code-1

Reviewed 11 November 2026. Fixes pushed the same day.

`main` still holds the frozen requirements, ERD, and the original `dj/` model pack. This branch is the runnable project.

## Fixed in this update

- `sales/admin.py` imports its models. `PaymentInline` is defined. Approve and reject actions are unchanged.
- `inventory/admin.py` imports its models. Transfer lines, locations, and purchase orders are registered. Send and receive still go through the stock ledger.
- `core/admin.py` keeps a single business-settings row. The permission methods are on the admin class, not loose functions.
- `config/urls.py` serves uploaded images while `DEBUG` is on.
- `core/__init__.py` added.
- `accounts/management/commands/__init__.py` added so `setup_roles` is a real command package.

## Still on you locally

The bad filename `accounts/management/commands/__init__,py` (comma) may still be in the branch until that blob is deleted. If both files exist, delete the comma one.

These were already committed and `.gitignore` will not remove them:

- `db.sqlite3`
- `__pycache__/`
- the `SECRET_KEY` inside `config/settings.py`

Rotate that key before the site is public. Do not commit the database again.

## What is solid

- Django 5.2 project, six apps, migrations.
- `AUTH_USER_MODEL = "accounts.User"`, timezone `Asia/Dhaka`, media settings.
- Model files match the frozen v1 pack.
- `python manage.py setup_roles` builds Owner, Store Staff, and Warehouse Staff groups.
- Stock levels and movements are read-only in admin.
- Orders and invoices cannot be added or deleted in admin.
- Below-cost lines are approved only when `user.can_approve_discounts` is true.
- A new return line calls `record_return()`.

## Not built yet

- Staff sales screen (there is still no way to create an order from the admin).
- Public catalogue.
- Admin does not block a staff user from editing `marketing_budget` on the product form. Use `set_marketing_budget()` when that screen is built.

## After you pull

```powershell
git pull origin Code-1
python manage.py check
python manage.py setup_roles
python manage.py runserver
```
