# Full Handoff Summary

**Project:** Blues Lifestyle Website  
**Date:** 8 November 2026  
**Purpose:** Complete memory so any AI or developer can continue cleanly.

---

## 1. Project Overview

Full-stack system for a small retail business in Bangladesh (VAT-registered).

- Public storefront + private back-office
- Products with size + colour variants
- Stock in 1 Outlet + 1 Warehouse + Pop-ups
- Channels: In-store, Online, Pop-up
- Team: Owner + 1–3 staff
- Data currently on paper / memory (large volume)

**Stack:** Django + MariaDB on cPanel  
**Payments:** COD primary, bKash later  
**Delivery:** Pathao (manual in v1)

---

## 2. Key Decisions Made in Conversation

1. Roles → Owner / Store Staff / Warehouse Staff (no Manager)
2. SKU → `{SUPPLIER_CODE}-{PRODUCT_CODE}-{SIZE_CODE}-{COLOR_CODE}`
3. Below-cost sales → Allowed, go to Pending, Owner later Approves/Rejects
4. Large discount flag → > 40% of list price
5. Coupons → Owner only + time activation
6. VAT → Per product percentage
7. Marketing budgets → Product-level + Event-level with progress tracking
8. Pop-up events → Auto-deactivate + rich event report including new customer phone list

---

## 3. Current Status

- Requirements: **Frozen**
- Models: First draft exists but needs updating for new features
- Frontend: Not started
- Actual Django project code: Not started
- Repo created: https://github.com/Sadmansam456-sudo/blues-lifestyle-website

---

## 4. Honest Scope Assessment

The current requirements are ambitious for a solo/part-time build.  
Core (stock ledger, sales screen, basic CRM, simple online + COD) should stay solid.  
Marketing budget system and full below-cost approval workflow can be moved to v1.1 if needed for speed.

---

## 5. Recommended Next Steps

1. Update Django models to match frozen requirements
2. Draw clean ERD
3. Design bulk product/variant entry (critical – data volume is large)
4. Create real Django project structure
5. Build staff sales screen + public catalogue
6. Deploy to cPanel
