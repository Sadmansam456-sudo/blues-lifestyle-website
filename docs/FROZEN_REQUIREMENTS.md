# Frozen Requirements – Blues Lifestyle Website

**Status:** Frozen on 5 November 2026  
**Document version:** 1.0

This is the official source of truth for all product decisions.

---

## 1. Project Summary

Build the website and back-office system for Blues Lifestyle, a VAT-registered retail business in Bangladesh.

Two sides:
- Public storefront (catalogue + guest checkout)
- Private staff system (inventory, CRM, sales, operations)

**Stack:** Django + MariaDB on cPanel  
**Target:** First working version (v1) in ~8 weeks

---

## 2. Roles & Permissions

| Role | Key Powers & Restrictions |
|------|---------------------------|
| **Owner** | Full access. Only role that can create coupon codes, edit marketing budgets, and approve/reject below-cost discounts. |
| **Store Staff** | Can sell, apply discounts, process returns, view customer history. Cannot create coupons. Cannot change marketing budgets. Can see remaining marketing budget. |
| **Warehouse Staff** | Stock movements, transfers, receiving, adjustments only. No sales or pricing access. |

No Manager role in v1.

---

## 3. SKU Naming Scheme (Locked)

```
{SUPPLIER_CODE}-{PRODUCT_CODE}-{SIZE_CODE}-{COLOR_CODE}
```

**Examples:**
- `RM-TS001-M-BLK`
- `ABC-JN045-32-IND`
- `XYZ-HD012-L-GRY`

| Part | Format | Notes |
|------|--------|-------|
| Supplier Code | 2–4 uppercase letters | Assigned per supplier |
| Product Code | 2–3 letters + 3 digits | Category/style + sequential |
| Size Code | 1–3 characters | S, M, L, XL, 32, 34… |
| Color Code | Exactly 3 letters | BLK, WHT, NVY, GRY… |

---

## 4. Pricing, Discounts & Approvals

- Prices stored **excluding** VAT
- VAT rate is set **per product** (percentage) and snapshotted on OrderItem
- Staff may freely type a selling price (with mandatory reason)

### Below-Cost Sales
- Sale is **allowed**
- Automatically marked **Pending**
- Owner later marks **Approved** or **Not Approved**
- Owner dashboard has three sections: Pending / Approved / Not Approved
- Email + in-app notification to Owner

### Large Discount Flag
- Any discount **> 40% of list price** is flagged on Owner dashboard

### Coupons
- Only Owner can create them
- Must have start & end date/time

---

## 5. Marketing Budget System

### Product-level
- Every product has a `marketing_budget`
- Owner can increase/decrease it
- Staff can log spend and see remaining budget (progress bar)
- Staff **cannot** change the budget amount

### Event-level
- When creating a Pop-up Event, Owner allocates a specific marketing budget for that event
- Independent of product budgets

---

## 6. Inventory & Stock

- Stock is **movement-ledger based** (immutable)
- Movement types: Opening Balance, Receipt, Sale, Transfer Out/In, Adjustment, Return to Stock, Write-off
- Everything tracked at **variant level** (size × colour)
- Opening stocktake entered as dated “Opening Balance” movements
- Returns inspected: Resellable → back to stock | Damaged → write-off

---

## 7. Pop-up Events

- Uses normal price list (manual bargaining allowed)
- Location **automatically deactivated** after `event_end` date
- Dedicated Event Report must include:
  - Setup cost
  - Marketing cost
  - Inventory taken (at cost)
  - Inventory brought back (unsold at cost)
  - Inventory profit
  - Total profit (all costs)
  - New customers count + list of phone numbers

---

## 8. Sales, Orders & Returns

- Two timestamps: `sale_datetime` + `entered_datetime`
- Optional paper receipt number for late-entered sales
- Order items store list price, charged price, cost, VAT rate & amount at sale time
- Payments are separate records (Cash / COD / bKash)
- Partial returns supported
- Walk-in sales allowed with no customer record

---

## 9. CRM

- Customers identified by normalised Bangladeshi mobile number
- Delivery addresses store Pathao city/zone/area
- Order count & total spent calculated from history
- Preferences derived from purchase history
- New customers at pop-ups tagged to that event

---

## 10. Design Principles

- Record every stock change as a movement
- Track stock/price/SKU per variant only
- Money as DECIMAL (never float)
- Prefer deactivating over deleting
- InnoDB + foreign keys + utf8mb4 + timestamps on every table
- Audit log of who changed what and when
- Copy price & cost onto order items at sale time

---

## 11. What is In v1 vs Later

**In v1:**
- Products & variants, stock per location, transfers, adjustments
- Search-and-tap sales screen + late entry
- Returns with condition check
- Public catalogue + guest COD checkout
- Basic reports + Owner discount dashboard
- Marketing budgets + event reporting
- Product images

**Deferred to v1.1+:**
- Live bKash payment
- Pathao API automation
- Customer login accounts
- Barcode scanning
- Full purchase-order workflow
- Loyalty / gift vouchers
- Advanced charts & exports
