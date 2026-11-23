# Blues Lifestyle — Project Handoff

**Updated:** 23 November 2026 (phase-A product, CSV, and PO audit work)
**Repository:** [blues-lifestyle-website](https://github.com/Sadmansam456-sudo/blues-lifestyle-website)  
**Branch:** `Code-1`  
**Purpose:** Current handoff for continuing the retail operations system and later public storefront.

This document replaces the older status snapshot that referenced commit `914b698` and a 17 November audit. It reflects local checks and owner decisions made on 23 November 2026. Code changes described below are local until reviewed, committed, and pushed.

## Current verified status

- Phase-A local additions: shared product list/cost prices, size-color variant generation, common/per-color images with color-image precedence, Owner-only CSV export and staged preview/explicit apply, and Owner-only deletion of unreceived draft POs with immutable snapshots.
- Targeted local tests passed for shared-price grid variants, color-image fallback, CSV preview/apply, PO deletion audit, and received-PO protection. These changes remain local until committed and pushed.
- Latest audit remains **1 FAIL, 15 WARN, 49 OK, 25 INFO**; `DEBUG=True` is the only FAIL. Other audit warnings remain.

- Django retail back office: Python 3.11, Django 5.2, six project apps (`core`, `accounts`, `catalog`, `inventory`, `sales`, `crm`), SQLite local database.
- Local data at the latest audit: 2 products, 9 variants, 1 image, 1 customer, one outlet, one warehouse, 9 stock-level rows, and 10 stock movements; no orders or invoices.
- The latest verified audit at 08:17 UTC reported **1 FAIL, 15 WARN, 49 OK, 25 INFO**. The remaining FAIL is local `DEBUG=True`. Deployment-security warnings remain and SQLite has not been tested against MariaDB `utf8mb4`.
- The marketing cache discrepancy for product `BL0001` was reconciled from the spend log. The subsequent audit reports no product or location marketing-total mismatch.
- Migrations applied locally include image path length, nonnegative stock, nullable unique bKash transaction ID, invoice discount fields, delivery cost/processing fields, payment edit logging, and payment fee/actor fields. Per-product packaging cost and per-order-item snapshots are migrated; `makemigrations --check --dry-run` is clean.
- The customer mobile normalization warning remains. The audit also notes migration app-level cycles that should be tested against a scratch MariaDB database.
- Existing management tools include role setup, CSV import, model dump, audit, marketing reconciliation, and purchase-order receiving.

## Git and local worktree

- Local branch is `Code-1`; its latest pushed documentation commit is `2fb9dbc` on `Remote-1/Code-1`. The supplied older commit reference `914b698` is not the current local HEAD.
- The working tree contains uncommitted application edits and generated migration files. These include the marketing-total source-of-truth change, model adjustments, admin edits, and migrations. They were validated locally, but **were not committed or pushed** as part of this documentation update.
- Other local changes also exist in `.vscode/settings.json`, `crm/models.py`, and `models_report.txt`; review these individually before staging. Never stage the entire working tree blindly.
- The GitHub repository is private. Keep it private. Older Git history may contain a retired secret, database, or compiled files; rotate credentials if needed, and do not make the repo public without a history review and purge plan.
- Do not commit `.env`, `.venv/`, `db.sqlite3`, generated audit/model reports, or secrets.

## Implemented locally since the older snapshot

- Product admin generates selected size ? color combinations at shared product-level list/cost prices. Existing variant identities remain locked; omitted combinations are not deleted.
- Product images can be common or color-specific. Storefront lookup prefers the selected color?s images and falls back to common images.
- Owner-only catalog export and staged CSV import include preview and an explicit apply action. Only rows present in the CSV are updated/created; omitted records are retained.
- Only Owners may delete an unreceived draft PO. A protected audit snapshot stores the PO lines, supplier/location, actor, and time; received POs and linked products/stock history are protected.

- Marketing spend rows are the source of truth; product/location cached totals refresh from signals, and `reconcile_marketing` can inspect or repair totals.
- bKash transaction IDs are normalized to `NULL` when blank and are uniquely constrained.
- Invoice snapshots include `discount_total` and `coupon_discount`; issue logic copies fee and discount totals.
- Product image path length is 255; save logic ensures a first/primary image and clears other primary flags.
- Stock levels reject negative values through a database check constraint.
- Admin edits make marketing spent read-only, restrict budget editing to owners, and prevent spend-log edits.
- Local, not-yet-committed changes add separate customer delivery charge and actual courier/processing expenses; Pathao API integration is planned, not implemented.
- New order-item VAT is set to zero for v1 while VAT fields remain for future activation. Existing historical VAT snapshots are not rewritten.
- Payment records track net amount received, bKash fee as a business expense, entry/update actor, timestamp, and an immutable before/after edit log. Store staff can edit payments only while an order is pending, confirmed, or dispatched; owners can edit any payment. Completed records cannot be changed by staff.
- Packaging is a business expense, excluded from customer totals. A per-product packaging cost is copied to each sold line and summed on the order for profit reporting; CSV import accepts `packaging_cost`.
- Pop-up profit reporting subtracts packaging, other fees, actual courier cost, courier processing, and bKash fees, while showing customer delivery charge separately.
- Delivery/payment/packaging migrations are applied locally. Targeted assertions passed for VAT zero, packaging snapshots, net bKash plus fee, and delivery charge/order total synchronization. Application changes remain uncommitted and unpushed.

## Remaining work and priorities

1. Verify catalog upload/preview/apply and color-image selection in the browser-based admin before staff use.
2. Marketing campaign/budget scopes and shoot reservation/write-off workflows remain future phases; they are not implemented.
3. Provide a prioritized lifestyle-brand operations feature backlog before expanding scope.

1. Review and commit the verified application changes selectively; keep unrelated worktree changes out unless intended.
2. Fix local/deployment configuration separation: `DEBUG=True` is acceptable only in local development. Production should use HTTPS, secure cookies, appropriate HSTS, and a non-default admin path after deployment topology is known.
3. Normalize the flagged customer mobile number using the correct source record, then rerun `audit_project`.
4. Test migrations and constraints on a scratch MariaDB database configured for `utf8mb4`; determine migration graph safety there.
5. Complete and test stock screens, atomic sale service, sales screen, returns/approval dashboard, pop-up/customer operations, and reports before operations go live.
6. Implement Pathao API integration for delivery charge/consignment; until credentials/approval are available, manually record delivery data and bKash receipts/fees.
7. Prepare backups, daily expired-pop-up handling, staff training, and a paper-parallel-run plan before production launch.
8. Defer public catalogue and guest checkout until the operations system is stable.

## Decisions

**Locked v1 decisions:**
- Launch operations first around mid-January; the public online store follows after operations stabilize.
- Import 400+ products via CSV plus manual corrections, performed by Blues Lifestyle staff or the owner.
- Negative stock is blocked with a database constraint.
- VAT is not required in v1: new order-item VAT and order totals are zero; fields remain for a later version. Existing snapshots are not rewritten.
- Customer total formula: item subtotal + VAT (zero in v1) + customer delivery charge + other customer fees − coupon discount. Packaging expense is not charged separately; `discount_total` is informational and is not deducted again.
- Pathao’s API should supply the customer delivery charge and consignment data when available. Store/owner can enter or correct delivery records while an order is active until API integration is delivered.
- Actual courier expense and courier processing fee are separate business costs, entered from settlement data. Profit reports show customer delivery charges separately and subtract actual courier costs.
- Packaging is a per-product business expense, snapshotted on order items and excluded from the customer total.
- Payments support split methods. Record the net amount received; bKash fee is a separate business expense and is not charged to the customer. Cash/COD fee is zero.
- Store staff may create/edit payment records only while the order is pending, confirmed, or dispatched. Once completed, only the owner can edit. Every create/edit records actor, timestamp, and before/after values for owner review. Payment entries cannot be deleted.
- If bKash API approval/sandbox is unavailable, use manual payment/fee entry and retain transaction records.

**Deferred to a later version / external confirmation:**
- VAT invoice format, VAT on returns/credit notes, and any VAT consultant requirements.
- EFD/SDC device needs.
- Pathao API credentials, approval, and integration timing.
- MariaDB `utf8mb4` verification and production deployment/security setup remain required before go-live.

## Suggested next verification sequence

Run from the project root in PowerShell with the project virtual environment:

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py audit_project
.\.venv\Scripts\python.exe manage.py reconcile_marketing --dry-run
```

Before committing, inspect `git status --short` and stage only reviewed paths. Keep unrelated editor/report changes out. Push only after application migrations, admin permissions, sales/payment accounting tests, and `git diff --check` pass. Do not rewrite history without a separate authorization and recovery plan.
