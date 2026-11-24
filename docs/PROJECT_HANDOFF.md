# Blues Lifestyle — Project Handoff

**Updated:** 24 November 2026 (Phase B campaigns, budgets, and shoot reservations)
**Repository:** [blues-lifestyle-website](https://github.com/Sadmansam456-sudo/blues-lifestyle-website)  
**Branch:** `Code-1`  
**Purpose:** Current handoff for continuing the retail operations system and later public storefront.

This document replaces the older status snapshot that referenced commit `914b698` and a 17 November audit. It reflects local checks and owner decisions made on 23 November 2026. Code changes described below are local until reviewed, committed, and pushed.

## Current verified status

- Docker Compose YAML validates and the local web image builds. MariaDB is healthy, Django responds HTTP 200 at `http://127.0.0.1:8000/`, and catalog/inventory migrations are applied in MariaDB.
- `./media:/app/media` is mounted read/write; an uploaded product image was verified inside the web container. Uploads persist on the host `media/` directory, excluded from Git and build context.

- Phase-A local additions: shared product list/cost prices, size-color variant generation, common/per-color images with color-image precedence, Owner-only CSV export and staged preview/explicit apply, and Owner-only deletion of unreceived draft POs with immutable snapshots.
- Targeted local tests passed for shared-price grid variants, color-image fallback, CSV preview/apply, PO deletion audit, and received-PO protection. These changes remain local until committed and pushed.
- Latest audit at 06:25 UTC: **1 FAIL, 15 WARN, 49 OK, 25 INFO**. `DEBUG=True` is the only FAIL; the color-aware primary-image audit now passes.

- Django retail back office: Python 3.11, Django 5.2, six project apps (`core`, `accounts`, `catalog`, `inventory`, `sales`, `crm`), SQLite local database.
- Local data at the latest audit: 2 products, 9 variants, 1 image, 1 customer, one outlet, one warehouse, 9 stock-level rows, and 10 stock movements; no orders or invoices.
- The latest verified audit at 08:17 UTC reported **1 FAIL, 15 WARN, 49 OK, 25 INFO**. The remaining FAIL is local `DEBUG=True`. Deployment-security warnings remain and SQLite has not been tested against MariaDB `utf8mb4`.
- The marketing cache discrepancy for product `BL0001` was reconciled from the spend log. The subsequent audit reports no product or location marketing-total mismatch.
- Migrations applied locally include image path length, nonnegative stock, nullable unique bKash transaction ID, invoice discount fields, delivery cost/processing fields, payment edit logging, and payment fee/actor fields. Per-product packaging cost and per-order-item snapshots are migrated; `makemigrations --check --dry-run` is clean.
- The customer mobile normalization warning remains. The audit also notes migration app-level cycles that should be tested against a scratch MariaDB database.
- Existing management tools include role setup, CSV import, model dump, audit, marketing reconciliation, and purchase-order receiving.

## Git and local worktree

- Local branch is `Code-1`; its latest pushed commit is `494dcd9` on `Remote-1/Code-1`. The supplied older commit reference `914b698` is not the current local HEAD.
- The working tree contains uncommitted application edits and generated migration files. These include the marketing-total source-of-truth change, model adjustments, admin edits, and migrations. They were validated locally, but **were not committed or pushed** as part of this documentation update.
- Other local changes also exist in `.vscode/settings.json`, `crm/models.py`, and `models_report.txt`; review these individually before staging. Never stage the entire working tree blindly.
- The GitHub repository is private. Keep it private. Older Git history may contain a retired secret, database, or compiled files; rotate credentials if needed, and do not make the repo public without a history review and purge plan.
- Do not commit `.env`, `.env.docker`, `.venv/`, `db.sqlite3`, `media/` uploads, generated audit/model reports, or secrets.

## Local Docker and uploaded images

- Start the local MariaDB/web stack with `docker compose up --build -d`.
- Open `http://127.0.0.1:8000/`; the root redirects to the Django admin login.
- Uploaded images live under host `media/` and are mounted into the web container at `/app/media`; keep this bind mount read/write.
- Database data persists in the named `db_data` volume. `.env.docker` is local-only and ignored by Git.
- Compose uses Django's development server for local development/testing, not production.

## Phase B added locally (not yet pushed)

- Marketing campaigns support Facebook/Instagram/other, scheduled/planned budgets, actual ad/content/shoot/creator costs, objective, notes, and selected variants.
- On Owner finalization, actual campaign cost is divided equally across selected variants and stored as immutable allocations. Product, category, and product-size budget caps are independent; each has separate remaining/spent reporting.
- Owner financial breakdown shows cap use, planned campaigns, and finalized allocations. Marketing is reported separately from operating profit.
- Shoot reservations reduce available stock without transfer movements. Owner confirms partial/full returns or posts a reasoned negative adjustment for write-offs. Stock admin shows physical, reserved, and available quantities. No email scheduling is included; Owner sees the work in admin.
- Product size/color selectors now use compact multi-select dropdowns.
- Django system checks and migration consistency pass. A Phase-B smoke test is not yet fully passing: one test expectation failed after validating campaign allocation and reservation values; temporary fixtures were cleaned and the stock ledger was reconciled with a compensating adjustment. Rerun focused business tests before release.

## Implemented locally since the older snapshot

- Product admin generates selected size and color combinations at shared product-level list/cost prices. Existing variant identities remain locked; omitted combinations are not deleted.
- Product images can be common or color-specific. Storefront lookup prefers the selected color's images and falls back to common images.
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

1. Verify catalog upload/preview/apply, color-image selection, campaign finalization, budgets, reservations, partial returns, and write-offs in focused tests and the browser admin.
2. Provide a prioritized lifestyle-brand operations feature backlog before expanding scope.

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

**Phase B decisions:**
- Product, category, and product-size caps are independent and displayed separately.
- Campaign actual costs divide evenly among selected variants and are snapshotted when finalized; planned spend is not actual spend.
- Shoot reservations reduce available stock, returns release the reservation, and write-offs require an Owner-provided reason and stock adjustment. No transfer movement or email reminders in this phase.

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
