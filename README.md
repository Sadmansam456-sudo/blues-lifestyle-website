# Blues Lifestyle Website

**Full-stack retail inventory, CRM and store operations system**

- **Public storefront** for customers  
- **Private back-office** for inventory, CRM, sales and staff operations  

**Stack:** Python (Django) + MariaDB on cPanel  
**Currency:** BDT  
**Location:** Bangladesh (VAT-registered business)  

---

## Project Status (as of 11 November 2026)

| Area | Status |
|------|--------|
| Requirements | **Frozen** (this branch) |
| Roles & Permissions | Locked in docs; group setup is on `Code-1` |
| SKU Scheme | Locked |
| ERD | Done — [docs/ERD.md](docs/ERD.md) |
| Django models | Frozen v1 rules, also copied into branch `Code-1` |
| Runnable project | Branch **`Code-1`**. Admin import errors fixed. Review: [docs/CODE_REVIEW.md on Code-1](https://github.com/Sadmansam456-sudo/blues-lifestyle-website/blob/Code-1/docs/CODE_REVIEW.md) |
| Frontend | Not started |
| Deployment | Not started |

`main` and `Code-1` are still separate histories. Do not merge them as one folder without checking paths (`dj/` here, apps at the root on `Code-1`).

---

## Quick Links

- [Django models (reference pack)](dj/README.md)
- [Frozen Requirements](docs/FROZEN_REQUIREMENTS.md)
- [Roles & Permissions](docs/ROLES_AND_PERMISSIONS.md)
- [SKU Naming Scheme](docs/SKU_SCHEME.md)
- [Entity relationship diagram](docs/ERD.md)
- [Original Build Plan Summary](docs/ORIGINAL_PLAN_SUMMARY.md)
- [Handoff Summary](docs/HANDOFF_SUMMARY.md)
- [Code-1 review](https://github.com/Sadmansam456-sudo/blues-lifestyle-website/blob/Code-1/docs/CODE_REVIEW.md)

---

## Tech Stack

- **Backend:** Django 5.2
- **Database:** SQLite locally, MariaDB on cPanel
- **Hosting:** cPanel (Setup Python App)
- **Payments:** COD (v1), bKash (later – fields prepared)
- **Delivery:** Pathao Courier (manual consignment ID in v1)

---

## Core Business Rules (Locked)

- Stock is movement-ledger based
- Everything is variant-level (size × colour)
- Prices stored **excluding** VAT
- VAT rate is **per product**
- Customers identified by mobile number
- Below-cost sales allowed but go to Pending → Owner Approves/Rejects
- Discounts > 40% of list price are flagged
- Only Owner can create coupons
- Product-level + Event-level marketing budgets
- Pop-up locations auto-deactivate after end date

---

## Next Steps

1. On your PC: `git pull origin Code-1`, then `python manage.py check` and `python manage.py setup_roles`
2. Enter opening data (locations, sizes, colours, suppliers, products)
3. Staff sales screen, then public catalogue
4. Deploy to cPanel
