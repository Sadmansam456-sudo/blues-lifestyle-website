# Django models (v1 draft, matches the frozen requirements)

Tested with Django 4.2 and 5.2 (also written to work on 6.x) using a smoke test
covering SKUs, price rules, below-cost approval, the immutable stock ledger,
transfers, partial and damaged returns, customer stats and invoice numbering.

## Set up
1. Copy the six folders (core, accounts, catalog, inventory, sales, crm) into your project.
2. Settings:
   - INSTALLED_APPS += ["core", "accounts", "catalog", "inventory", "sales", "crm"]
   - AUTH_USER_MODEL = "accounts.User"   (set this BEFORE the first migrate)
   - USE_TZ = True, TIME_ZONE = "Asia/Dhaka"
   - MariaDB: install mysqlclient and use the mysql backend; images need Pillow.
3. python manage.py makemigrations core accounts catalog inventory crm sales
   (migrations are not included on purpose; generate them for your Django version)
4. python manage.py migrate, then create the Owner user with role "owner".

## Rules to keep
- Change stock only through inventory/services.py (post_movement and friends).
- Build order items with OrderItem.from_variant(), then call order.recalculate().
- Run Location.deactivate_expired_popups() daily (cPanel cron). Location.is_open is correct without it.
- Run inventory.services.check_stock_levels() now and then; it should return [].

## v1 model set (complete for the frozen rules)
- `catalog.MarketingSpend` plus `record_marketing_spend()` and `set_marketing_budget()`.
  Staff can log spend. Only the Owner can change the budget or post a reversing (negative) amount.
  `marketing_spent` / `event_marketing_spent` are caches of those rows.
- `inventory.PurchaseOrder` and `PurchaseOrderItem`. Receive goods with
  `inventory.services.receive_purchase_order()`, which posts RECEIPT movements.
- `inventory.reports.event_report(location)` for pop-up profit, stock taken / brought back,
  and the new-customer phone list. A customer's first sale location is tagged automatically.
- `Order.packing_cost` and `Order.other_fees`, included in `grand_total` and copied onto the invoice.
- `core.OwnerNotification` plus a `post_save` signal. A below-cost line creates an in-app alert
  and emails `BusinessSettings.owner_alert_email` when that address is set. The sale is still allowed.

## Not in these models yet (by design, v1.1)
- Shifts, Pathao API calls, bKash API calls, admin screens, the spreadsheet import tool.
