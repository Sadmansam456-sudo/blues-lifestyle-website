# Blues Lifestyle — Code-1

Runnable Django project for the retail back office. Requirements and the ERD live on `main` until the branches are merged.

**Status (11 November 2026):** local project runs on SQLite. Admin, migrations, and role groups are in progress. See [docs/CODE_REVIEW.md](docs/CODE_REVIEW.md) before the next change. `sales/admin.py` and `inventory/admin.py` currently fail to import.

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
python manage.py runserver
```

Admin: http://127.0.0.1:8000/admin/

Do not commit `.venv/`, `db.sqlite3`, or a production `SECRET_KEY`.
