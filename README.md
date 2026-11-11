# Blues Lifestyle — Code-1

Runnable Django project for the retail back office. Requirements and the ERD live on `main`.

**Status (11 November 2026):** admin import errors are fixed. Pull this branch, then run `python manage.py check`.

Review: [docs/CODE_REVIEW.md](docs/CODE_REVIEW.md)

## Layout

```text
manage.py
config/          settings, urls
accounts/        users, roles, setup_roles
catalog/         products, prices, coupons, marketing
inventory/       locations, ledger, transfers, purchase orders
sales/           orders, payments, returns, invoices
crm/             customers
core/            business settings, audit, owner alerts
```

## Local run

```powershell
.\.venv\Scripts\Activate.ps1
python manage.py migrate
python manage.py setup_roles
python manage.py check
python manage.py runserver
```

Admin: http://127.0.0.1:8000/admin/

Do not commit `.venv/`, `db.sqlite3`, or a production `SECRET_KEY`.
