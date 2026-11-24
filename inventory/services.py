"""All stock changes go through here so the ledger and StockLevel never drift apart."""
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import StockLevel, StockMovement, StockTransfer


class InsufficientStock(Exception):
    pass


@transaction.atomic
def post_movement(*, variant, location, quantity, movement_type, user=None, unit_cost=None,
                  occurred_at=None, note="", transfer=None, order_item=None, return_item=None,
                  allow_negative=False, ignore_shoot_reservations=False):
    """Write one ledger row and update the cached level in the same transaction."""
    if quantity == 0:
        raise ValueError("Quantity cannot be zero.")
    level, _ = StockLevel.objects.select_for_update().get_or_create(
        variant=variant, location=location, defaults={"quantity": 0}
    )
    new_qty = level.quantity + quantity
    if new_qty < 0 and not allow_negative:
        raise InsufficientStock(f"{variant.sku} at {location.code}: only {level.quantity} in stock.")
    if quantity < 0 and not ignore_shoot_reservations:
        from .shoots import reserved_quantity
        reserved = reserved_quantity(variant=variant, location=location)
        if level.quantity - reserved + quantity < 0:
            raise InsufficientStock(f"{variant.sku} at {location.code}: {reserved} unit(s) reserved for shoots.")
    movement = StockMovement.objects.create(
        variant=variant, location=location, quantity=quantity, movement_type=movement_type,
        unit_cost=variant.cost_price if unit_cost is None else unit_cost,
        occurred_at=occurred_at or timezone.now(), created_by=user, note=note,
        transfer=transfer, order_item=order_item, return_item=return_item,
    )
    level.quantity = new_qty
    level.save(update_fields=["quantity", "updated_at"])
    return movement


@transaction.atomic
def send_transfer(transfer, user=None):
    for item in transfer.items.select_related("variant"):
        post_movement(variant=item.variant, location=transfer.from_location, quantity=-item.quantity_sent,
                      movement_type=StockMovement.Type.TRANSFER_OUT, user=user, transfer=transfer)
    transfer.status = StockTransfer.Status.IN_TRANSIT
    transfer.sent_at = timezone.now()
    transfer.save(update_fields=["status", "sent_at", "updated_at"])


@transaction.atomic
def receive_transfer(transfer, user=None, received=None):
    """received: optional {item_id: quantity}. Defaults to everything sent.

    A shortfall is NOT hidden: sent minus received stays unaccounted
    until someone posts an adjustment or damaged write-off.
    """
    received = received or {}
    for item in transfer.items.select_related("variant"):
        qty = received.get(item.id, item.quantity_sent)
        item.quantity_received = qty
        item.save(update_fields=["quantity_received"])
        if qty > 0:
            post_movement(variant=item.variant, location=transfer.to_location, quantity=qty,
                          movement_type=StockMovement.Type.TRANSFER_IN, user=user, transfer=transfer)
    transfer.status = StockTransfer.Status.RECEIVED
    transfer.received_at = timezone.now()
    transfer.save(update_fields=["status", "received_at", "updated_at"])


@transaction.atomic
def receive_purchase_order(purchase_order, received, user=None):
    """received: {item_id: quantity_now}. Posts RECEIPT movements and updates the PO status.

    quantity_now is the amount arriving in this delivery, not the lifetime total.
    """
    from .models import PurchaseOrder

    if purchase_order.status == PurchaseOrder.Status.CANCELLED:
        raise ValueError("This purchase order is cancelled.")
    any_open = False
    for item in purchase_order.items.select_related("variant"):
        qty = int(received.get(item.id, 0) or 0)
        if qty < 0:
            raise ValueError("Received quantity cannot be negative.")
        remaining = item.quantity_ordered - item.quantity_received
        if qty > remaining:
            raise ValueError(f"{item.variant.sku}: only {remaining} still on order.")
        if qty:
            post_movement(
                variant=item.variant, location=purchase_order.location, quantity=qty,
                movement_type=StockMovement.Type.RECEIPT, user=user, unit_cost=item.unit_cost,
                note=purchase_order.po_number,
            )
            item.quantity_received += qty
            item.save(update_fields=["quantity_received"])
        if item.quantity_received < item.quantity_ordered:
            any_open = True
    if not purchase_order.items.exists():
        return purchase_order
    fully = not any_open and all(i.quantity_received >= i.quantity_ordered for i in purchase_order.items.all())
    started = purchase_order.items.filter(quantity_received__gt=0).exists()
    if fully:
        purchase_order.status = PurchaseOrder.Status.RECEIVED
    elif started:
        purchase_order.status = PurchaseOrder.Status.PARTIAL
    purchase_order.save(update_fields=["status", "updated_at"])
    return purchase_order


@transaction.atomic
def record_return(return_item, location, user=None):
    """Resellable: back in stock. Damaged: in, then written off, so the trail stays visible."""
    from sales.models import ReturnItem

    order_item = return_item.order_item
    common = dict(variant=order_item.variant, location=location, user=user,
                  unit_cost=order_item.unit_cost, return_item=return_item)
    post_movement(quantity=return_item.quantity, movement_type=StockMovement.Type.RETURN_TO_STOCK, **common)
    if return_item.condition == ReturnItem.Condition.DAMAGED:
        post_movement(quantity=-return_item.quantity, movement_type=StockMovement.Type.DAMAGED_WRITE_OFF, **common)


def check_stock_levels():
    """Return [(variant_id, location_id, cached, ledger)] where they disagree. Should be empty."""
    ledger = {(r["variant"], r["location"]): r["total"]
              for r in StockMovement.objects.values("variant", "location").annotate(total=Sum("quantity"))}
    bad = []
    for level in StockLevel.objects.all():
        expected = ledger.pop((level.variant_id, level.location_id), 0)
        if level.quantity != expected:
            bad.append((level.variant_id, level.location_id, level.quantity, expected))
    bad.extend((v, l, 0, total) for (v, l), total in ledger.items() if total != 0)
    return bad


@transaction.atomic
def rebuild_stock_levels():
    """Recalculate every StockLevel from the ledger (the ledger is the truth)."""
    StockLevel.objects.all().delete()
    rows = StockMovement.objects.values("variant", "location").annotate(total=Sum("quantity"))
    StockLevel.objects.bulk_create(
        [StockLevel(variant_id=r["variant"], location_id=r["location"], quantity=r["total"]) for r in rows]
    )
