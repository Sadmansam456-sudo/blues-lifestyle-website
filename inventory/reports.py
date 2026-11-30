"""Pop-up event profit. Numbers are calculated, never typed, except setup cost and marketing budget."""
from decimal import Decimal

from django.db.models import Sum

from core.utils import money

ZERO = Decimal("0.00")


def _movement_cost(qs):
    total = ZERO
    for row in qs.values("quantity", "unit_cost"):
        qty = row["quantity"] or 0
        cost = row["unit_cost"] or ZERO
        total += Decimal(qty) * cost
    return money(total)


def event_report(location):
    """Report for one pop-up location.

    Inventory taken  = cost of TRANSFER_IN movements at this location.
    Inventory back   = cost of TRANSFER_OUT movements (quantity is negative, so cost is flipped).
    Still here       = current StockLevel x each variant's cost price.
    Sold COGS        = order-item cost at this location, minus resellable returns.
    Inventory profit = sales excluding VAT minus sold COGS.
    Total profit = inventory profit minus setup, marketing, packaging, other fees,
    actual courier cost, courier processing fees, and bKash fees. Customer delivery
    charges are reported separately and are not counted as courier expense.
    New customers    = people whose first purchase was here, plus guest phones on those orders.
    """
    from crm.models import Customer
    from sales.models import Order, OrderItem, ReturnItem

    from .models import StockLevel, StockMovement

    if location.location_type != location.Type.POPUP:
        raise ValueError("Event report is only for pop-up locations.")

    taken_cost = _movement_cost(StockMovement.objects.filter(
        location=location, movement_type=StockMovement.Type.TRANSFER_IN,
    ))
    brought_cost = money(-_movement_cost(StockMovement.objects.filter(
        location=location, movement_type=StockMovement.Type.TRANSFER_OUT,
    )))

    still_cost = ZERO
    for level in StockLevel.objects.filter(location=location).select_related("variant"):
        still_cost += Decimal(level.quantity) * (level.variant.cost_price or ZERO)
    still_cost = money(still_cost)

    sold = OrderItem.objects.filter(order__location=location).exclude(order__status=Order.Status.CANCELLED)
    sales_ex_vat = money(sum((row.line_subtotal for row in sold), ZERO))
    sold_cogs = money(sum((row.unit_cost * row.quantity for row in sold), ZERO))

    returned = ReturnItem.objects.filter(
        order_item__order__location=location,
        condition=ReturnItem.Condition.RESELLABLE,
    ).exclude(order_item__order__status=Order.Status.CANCELLED)
    returned_cogs = ZERO
    returned_sales = ZERO
    for item in returned.select_related("order_item"):
        returned_cogs += item.order_item.unit_cost * item.quantity
        returned_sales += item.order_item.unit_price * item.quantity
    returned_cogs = money(returned_cogs)
    returned_sales = money(returned_sales)

    net_sales = money(sales_ex_vat - returned_sales)
    net_cogs = money(sold_cogs - returned_cogs)
    inventory_profit = money(net_sales - net_cogs)

    fees = Order.objects.filter(location=location).exclude(status=Order.Status.CANCELLED).aggregate(
        packing=Sum("packing_cost"), other=Sum("other_fees"),
        courier=Sum("delivery__courier_cost"), courier_processing=Sum("delivery__courier_processing_fee"),
        delivery_charge=Sum("delivery_charge"),
    )
    packing = money(fees["packing"] or ZERO)
    other = money(fees["other"] or ZERO)
    courier = money(fees["courier"] or ZERO)
    courier_processing = money(fees["courier_processing"] or ZERO)
    delivery_charge_collected = money(fees["delivery_charge"] or ZERO)
    from sales.models import Payment
    bkash_fees = money(Payment.objects.filter(order__location=location, method=Payment.Method.BKASH)
                       .exclude(order__status=Order.Status.CANCELLED).aggregate(total=Sum("fee_amount"))["total"] or ZERO)
    setup = money(location.event_setup_cost or ZERO)
    marketing = money(location.event_marketing_spent or ZERO)
    total_profit = money(inventory_profit + delivery_charge_collected - setup - marketing - packing - other
                         - courier - courier_processing - bkash_fees)

    new_customers = []
    for customer in Customer.objects.new_at(location).order_by("name", "mobile"):
        new_customers.append({"name": customer.name, "mobile": customer.mobile, "guest": False})
    seen = {row["mobile"] for row in new_customers}
    guest_orders = (
        Order.objects.filter(location=location, customer__isnull=True)
        .exclude(status=Order.Status.CANCELLED)
        .exclude(contact_phone="")
        .order_by("contact_phone")
    )
    for order in guest_orders:
        if order.contact_phone not in seen:
            seen.add(order.contact_phone)
            new_customers.append({"name": order.contact_name, "mobile": order.contact_phone, "guest": True})

    return {
        "location": location.name,
        "setup_cost": setup,
        "marketing_budget": money(location.event_marketing_budget or ZERO),
        "marketing_cost": marketing,
        "marketing_remaining": money((location.event_marketing_budget or ZERO) - (location.event_marketing_spent or ZERO)),
        "inventory_taken_cost": taken_cost,
        "inventory_brought_back_cost": brought_cost,
        "inventory_still_here_cost": still_cost,
        "sales_ex_vat": net_sales,
        "sold_cogs": net_cogs,
        "inventory_profit": inventory_profit,
        "packing_cost": packing,
        "other_fees": other,
        "delivery_charge_collected": delivery_charge_collected,
        "courier_cost": courier,
        "courier_processing_fee": courier_processing,
        "bkash_fees": bkash_fees,
        "total_profit": total_profit,
        "new_customer_count": len(new_customers),
        "new_customers": new_customers,
    }