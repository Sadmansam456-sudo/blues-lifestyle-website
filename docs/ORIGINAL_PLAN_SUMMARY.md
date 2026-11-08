# Original Build Plan Summary

This is a condensed version of the original detailed plan shared at the start of the project (Draft v1, 5 November 2026).

## Phase Overview (8 weeks target)

| Phase | Goal | Weeks |
|-------|------|-------|
| 1. Discovery & scoping | Agree what is being built | 1 |
| 2. Database design | Solid data foundation | 1–2 |
| 3. Backend API | Core logic + security | 2–3 |
| 4. Inventory module | Know what is where | 3–4 |
| 5. CRM module (basic) | Know the customers | 5 |
| 6. Store & staff operations | Run the day | 5–6 |
| 7. Frontend & public site | Usable by people | 6–7 |
| 8. Testing, security, launch | Go live safely | 8 |

## Core Table Groups (from original plan)

- Access (users & roles)
- Locations (outlet / warehouse / pop-up)
- Catalog & pricing (products, variants, price rules, coupons)
- Inventory (stock levels, movements, transfers, POs)
- Sales (orders, items, payments, deliveries, returns, invoices)
- CRM (customers, addresses, preferences)
- Staff operations
- System (audit log)

## Design Principles (original)

- Record every stock change as a movement
- Track stock/price/SKU per variant
- Prices excluding VAT, VAT snapshotted on order items
- Money as DECIMAL
- Soft delete preferred
- InnoDB + FKs + timestamps
- Copy list price / charged price / cost at sale time

## Open Questions from Original Plan (mostly answered later)

- bKash API approval timing → “soon”
- Volume of data → “a lot”
- Staff discount limits → resolved with Pending approval flow
- Profit calculation → expanded with marketing & extra costs
- VAT / EFD requirements → still waiting on consultant
