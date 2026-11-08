# Roles & Permissions

## Roles

| Role | Django Group | Primary Users |
|------|--------------|---------------|
| Owner | `Owner` | Business owner |
| Store Staff | `Store Staff` | Outlet / till staff |
| Warehouse Staff | `Warehouse Staff` | Warehouse staff |

A person can belong to both Store Staff and Warehouse Staff.

## Permission Matrix (v1)

| Action | Owner | Store Staff | Warehouse Staff |
|--------|-------|-------------|-----------------|
| Search-and-tap sales | ✅ | ✅ | ❌ |
| Late entry of paper sales | ✅ | ✅ | ❌ |
| Price override (with reason) | ✅ | ✅* | ❌ |
| Process returns | ✅ | ✅ | ❌ |
| Create coupon codes | ✅ | ❌ | ❌ |
| Approve/Reject below-cost | ✅ | ❌ | ❌ |
| Edit marketing budgets | ✅ | ❌ | ❌ |
| View marketing remaining | ✅ | ✅ | ❌ |
| View stock all locations | ✅ | ✅ (read) | ✅ |
| Stock adjustments | ✅ | ❌ | ✅ |
| Stock transfers | ✅ | ❌ | ✅ |
| Receive purchase orders | ✅ | ❌ | ✅ |
| Create/edit products | ✅ | ❌ | ❌ |
| Change list/cost prices | ✅ | ❌ | ❌ |
| View full reports | ✅ | Limited | ❌ |
| Manage users & roles | ✅ | ❌ | ❌ |
| View audit log | ✅ | ❌ | ❌ |

*Store Staff can override price but below-cost goes to Pending for Owner decision.
