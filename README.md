# Blues Lifestyle Website

**Full-stack retail inventory, CRM and store operations system**

- **Public storefront** for customers  
- **Private back-office** for inventory, CRM, sales and staff operations  

**Stack:** Python (Django) + MariaDB on cPanel  
**Currency:** BDT  
**Location:** Bangladesh (VAT-registered business)  

---

## Project Status (as of 8 November 2026)

| Area | Status |
|------|--------|
| Requirements | **Frozen** |
| Roles & Permissions | Locked |
| SKU Scheme | Locked |
| Django Models (first draft) | Exists – needs update |
| Frontend | Not started |
| Codebase | Not started |
| Deployment | Not started |

---

## Quick Links

- [Frozen Requirements](docs/FROZEN_REQUIREMENTS.md)
- [Roles & Permissions](docs/ROLES_AND_PERMISSIONS.md)
- [SKU Naming Scheme](docs/SKU_SCHEME.md)
- [Original Build Plan Summary](docs/ORIGINAL_PLAN_SUMMARY.md)
- [Handoff Summary](docs/HANDOFF_SUMMARY.md)

---

## Tech Stack

- **Backend:** Django
- **Database:** MariaDB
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

## Repository Structure (planned)

```
blues-lifestyle-website/
├── docs/                  # All project documentation
├── apps/
│   ├── accounts/
│   ├── catalog/
│   ├── inventory/
│   ├── sales/
│   ├── crm/
│   └── core/
├── config/                # Django settings
├── templates/
├── static/
├── requirements.txt
└── manage.py
```

---

## Next Steps

1. Update Django models to match frozen requirements
2. Create ERD
3. Design bulk-entry tools
4. Build core apps
5. Staff sales screen + public catalogue
6. Deploy to cPanel
