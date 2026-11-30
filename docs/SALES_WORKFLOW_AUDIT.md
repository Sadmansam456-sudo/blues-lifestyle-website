# Sales workflow audit

**Reviewed:** 30 November 2026
**Scope:** Current local checkout, with the repository graph used as a secondary reference.

| Checklist item | Status | Findings |
|---|---|---|
| Verify complete sales-screen workflow | **No** | No sales-screen view or route is present; the root URL redirects to Django admin. |
| Verify delivery status transitions | **No** | Delivery status choices are defined, but valid transition rules are not enforced. |
| Complete refund execution and reconciliation | **No** | Returns record a refund method and amount, but there is no refund execution or reconciliation workflow. |
| Ensure returned goods update inventory correctly | **Yes** | `inventory.services.record_return()` posts a return-to-stock movement and writes damaged items off. The sales-return admin calls it for newly added return items. This path has no sales-return tests. |
| Verify cancellation and payment reversal | **No** | Cancellation status exists, but cancellation does not reverse payments or stock. |
| Add sales reconciliation reports | **No** | `inventory.reports` contains a pop-up event report, not a sales reconciliation report. |
| Test invoice serial integrity | **No** | Invoice issuance uses a counter and serials are unique, but there are no sales tests for serial integrity. |
| Test order lifecycle permissions | **No** | Role permissions and admin checks exist, but lifecycle permission tests are absent. |

## Validation

Django system checks passed, and the existing test suite passed (3 tests) using the local SQLite test database. Those tests cover catalog campaigns and stock-shoot reservations; they do not exercise sales workflows.

## Graph freshness

The graph reported 964 nodes and 1,623 edges and was indexed at commit `1e85933`. The local checkout reviewed for this audit is at `974c8ea`, so graph results may not include the current checkout. Findings above were checked against the local source files.
