# Blues Lifestyle — Project Handoff

**Updated:** 23 November 2026  
**Repository:** [blues-lifestyle-website](https://github.com/Sadmansam456-sudo/blues-lifestyle-website)  
**Branch:** `Code-1`  
**Purpose:** Current handoff for continuing the retail operations system and later public storefront.

This document replaces the older status snapshot that referenced commit `914b698` and a 17 November audit. It reflects the local checkout and checks verified on 23 November 2026. It does not claim uncommitted code has been pushed.

## Current verified status

- Django retail back office: Python 3.11, Django 5.2, six project apps (`core`, `accounts`, `catalog`, `inventory`, `sales`, `crm`), SQLite local database.
- Local data at the latest audit: 2 products, 9 variants, 1 image, 1 customer, one outlet, one warehouse, 9 stock-level rows, and 10 stock movements; no orders or invoices.
- The latest audit reported **1 FAIL, 15 WARN, 49 OK, 25 INFO**. The remaining FAIL is local `DEBUG=True`. Deployment-security warnings remain and SQLite has not been tested against MariaDB `utf8mb4`.
- The marketing cache discrepancy for product `BL0001` was reconciled from the spend log. The subsequent audit reports no product or location marketing-total mismatch.
- Locally applied migrations cover image path length, nonnegative stock, the nullable unique bKash transaction ID, and invoice discount fields. `makemigrations --check --dry-run` reports no model/migration drift; `manage.py check` passes.
- The customer mobile normalization warning remains. The audit also notes migration app-level cycles that should be tested against a scratch MariaDB database.
- Existing management tools include role setup, CSV import, model dump, audit, marketing reconciliation, and purchase-order receiving.

## Git and local worktree

- Local branch is `Code-1`; its last commit is `0c01fb2` and was reported aligned with `Remote-1/Code-1` during inspection. The supplied older commit reference `914b698` is not the current local HEAD.
- The working tree contains uncommitted application edits and generated migration files. These include the marketing-total source-of-truth change, model adjustments, admin edits, and migrations. They were validated locally, but **were not committed or pushed** as part of this documentation update.
- Other local changes also exist in `.vscode/settings.json`, `crm/models.py`, and `models_report.txt`; review these individually before staging. Never stage the entire working tree blindly.
- The GitHub repository is private. Keep it private. Older Git history may contain a retired secret, database, or compiled files; rotate credentials if needed, and do not make the repo public without a history review and purge plan.
- Do not commit `.env`, `.venv/`, `db.sqlite3`, generated audit/model reports, or secrets.

## Implemented locally since the older snapshot

- Marketing spend rows are the source of truth; product/location cached totals refresh from signals, and `reconcile_marketing` can inspect or repair totals.
- bKash transaction IDs are normalized to `NULL` when blank and are uniquely constrained.
- Invoice snapshots include `discount_total` and `coupon_discount`; issue logic copies fee and discount totals.
- Product image path length is 255; save logic ensures a first/primary image and clears other primary flags.
- Stock levels reject negative values through a database check constraint.
- Admin edits make marketing spent read-only, restrict budget editing to owners, and prevent spend-log edits.
- Local migrations were generated and applied; these changes still need a code commit and remote push after reviewing the complete worktree.

## Remaining work and priorities

1. Review and commit the verified application changes selectively; keep unrelated worktree changes out unless intended.
2. Fix local/deployment configuration separation: `DEBUG=True` is acceptable only in local development. Production should use HTTPS, secure cookies, appropriate HSTS, and a non-default admin path after deployment topology is known.
3. Normalize the flagged customer mobile number using the correct source record, then rerun `audit_project`.
4. Test migrations and constraints on a scratch MariaDB database configured for `utf8mb4`; determine migration graph safety there.
5. Complete and test stock screens, atomic sale service, sales screen, returns/approval dashboard, pop-up/customer operations, and reports before operations go live.
6. Prepare backups, daily expired-pop-up handling, staff training, and a paper-parallel-run plan before production launch.
7. Defer public catalogue and guest checkout until the operations system is stable, unless schedule and scope decisions change.

## Decisions

**Selected in the current local implementation:**
- Negative stock is blocked with a database constraint.
- The order total follows: subtotal + VAT + delivery + packing + other fees − coupon discount; `discount_total` is informational and is not deducted a second time. Confirm VAT treatment of fees/coupons with the VAT consultant before production invoicing.

**Awaiting owner/provider confirmation:**
- Launch target: operations first around mid-January, or retain 30 December by dropping the online store and two reports.
- Who will share data entry for 400+ products?
- Who may enter/edit Pathao consignment IDs: store or warehouse staff?
- Should profit include courier charges, bKash fees, and packaging?
- Expected date for bKash API approval and sandbox access.
- Whether the outlet needs an EFD/SDC device, invoice requirements, and VAT treatment/credit notes for returns.
- Whether any other previously listed choices have changed; unresolved choices should stay pending until explicitly decided.

## Suggested next verification sequence

Run from the project root in PowerShell with the project virtual environment:

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py audit_project
.\.venv\Scripts\python.exe manage.py reconcile_marketing --dry-run
```

Before committing, inspect `git status --short` and stage only reviewed paths. After the app changes are committed, push the intended branch to the private repository; do not rewrite history without a separate authorization and recovery plan.
