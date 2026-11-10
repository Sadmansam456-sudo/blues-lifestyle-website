# Entity relationship diagram

v1 models in `dj/`. Money is DECIMAL (BDT). Stock changes only through `StockMovement`. Prices on `OrderItem` are snapshots.

```mermaid
erDiagram
    User ||--o{ Order : sells
    User ||--o{ StockMovement : records
    User ||--o{ MarketingSpend : records
    User ||--o{ PurchaseOrder : creates
    User }o--o| Location : default_location

    Supplier ||--o{ Product : supplies
    Supplier ||--o{ PurchaseOrder : fulfills
    Category ||--o{ Product : classifies
    Category ||--o{ Category : parent
    Product ||--o{ ProductVariant : "size x color"
    Product ||--o{ ProductImage : has
    Product ||--o{ MarketingSpend : budget
    Size ||--o{ ProductVariant : size
    Color ||--o{ ProductVariant : color
    ProductVariant ||--o{ StockLevel : "qty per location"
    ProductVariant ||--o{ StockMovement : ledger
    ProductVariant ||--o{ OrderItem : sold_as
    ProductVariant ||--o{ PurchaseOrderItem : ordered
    ProductVariant ||--o{ StockTransferItem : moved

    PriceRule }o--o| Product : targets
    PriceRule }o--o| ProductVariant : targets
    PriceRule }o--o| Category : targets
    PriceRule }o--o| Location : optional
    Coupon ||--o{ CouponRedemption : used
    Coupon }o--o| User : created_by

    Location ||--o{ StockLevel : holds
    Location ||--o{ StockMovement : at
    Location ||--o{ Order : sold_at
    Location ||--o{ MarketingSpend : event_budget
    Location ||--o{ PurchaseOrder : receives_at
    StockTransfer ||--o{ StockTransferItem : lines
    StockTransfer }o--|| Location : from
    StockTransfer }o--|| Location : to
    StockMovement }o--o| StockTransfer : from_transfer
    StockMovement }o--o| OrderItem : from_sale
    PurchaseOrder ||--o{ PurchaseOrderItem : lines

    Customer ||--o{ Order : places
    Customer ||--o{ CustomerAddress : has
    Customer }o--o| Location : first_seen
    Order ||--|{ OrderItem : lines
    Order ||--o{ Payment : paid_by
    Order ||--o| Delivery : shipped
    Order ||--o| Invoice : invoiced
    Order ||--o| CouponRedemption : coupon
    Order ||--o{ SalesReturn : returned
    SalesReturn ||--|{ ReturnItem : lines
    ReturnItem }o--|| OrderItem : of
    OrderItem ||--o{ OwnerNotification : below_cost
    OrderItem }o--o| PriceRule : applied
```

## How to read the important links

| From | To | Meaning |
|---|---|---|
| ProductVariant | StockMovement | Every stock change. StockLevel is only a cache of the sum. |
| ProductVariant | OrderItem | List price, charged price, cost, and VAT are copied at sale time. |
| OrderItem.approval_status | Owner | `pending` / `approved` / `not_approved` when sold below cost. |
| Location (popup) | MarketingSpend | Event marketing budget is separate from product budget. |
| Customer.mobile | Order | Identity. Walk-in orders may have no customer. |
| Customer.first_seen_location | Location | First purchase location. Used for the pop-up new-customer phone list. |
| Invoice.serial_number | InvoiceCounter | Unbroken serial. Cancel, never delete. |

## Not stored as their own tables

Event profit is calculated by `inventory.reports.event_report()`. It is not a table. Business settings are one row (`BusinessSettings`, always pk = 1).
