"""Owner-managed shoot reservations. Reservations reduce availability without moving stock."""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import StockLevel, StockMovement


def reserved_quantity(*, variant, location, exclude_reservation=None):
    from .models import ShootReservationItem
    qs = ShootReservationItem.objects.filter(
        variant=variant, source_location=location, reservation__status__in=(
            ShootReservation.Status.PLANNED, ShootReservation.Status.ACTIVE,
        ),
    )
    if exclude_reservation is not None:
        qs = qs.exclude(reservation=exclude_reservation)
    totals = qs.aggregate(
        reserved=Sum("quantity_reserved"),
        returned=Sum("quantity_returned"),
        written_off=Sum("quantity_written_off"),
    )
    reserved = totals["reserved"] or 0
    returned = totals["returned"] or 0
    written_off = totals["written_off"] or 0
    return reserved - returned - written_off


def available_quantity(*, variant, location):
    level = StockLevel.objects.filter(variant=variant, location=location).values_list("quantity", flat=True).first() or 0
    return level - reserved_quantity(variant=variant, location=location)


@transaction.atomic
def reserve_for_shoot(*, reservation, variant, location, quantity):
    level = StockLevel.objects.select_for_update().filter(variant=variant, location=location).first()
    current = level.quantity if level else 0
    if quantity <= 0:
        raise ValidationError("Reserved quantity must be positive.")
    if current - reserved_quantity(variant=variant, location=location) < quantity:
        raise ValidationError(f"Only {current - reserved_quantity(variant=variant, location=location)} available for {variant.sku}.")
    if reservation.status not in (ShootReservation.Status.PLANNED, ShootReservation.Status.ACTIVE):
        raise ValidationError("Reservations can only be added to planned or active shoots.")
    return ShootReservationItem.objects.create(
        reservation=reservation, variant=variant, source_location=location, quantity_reserved=quantity,
    )


@transaction.atomic
def confirm_shoot_return(*, item, quantity, user):
    if not _owner(user):
        raise PermissionError("Only an Owner can resolve shoot inventory.")
    locked = ShootReservationItem.objects.select_for_update().get(pk=item.pk)
    remaining = locked.quantity_reserved - locked.quantity_returned - locked.quantity_written_off
    if quantity <= 0 or quantity > remaining:
        raise ValidationError(f"Return quantity must be between 1 and {remaining}.")
    if locked.reservation.status not in (ShootReservation.Status.PLANNED, ShootReservation.Status.ACTIVE):
        raise ValidationError("Only an active or planned reservation can be resolved.")
    locked.quantity_returned += quantity
    locked.return_quantity = 0
    locked.returned_by = user
    locked.returned_at = timezone.now()
    locked.save(update_fields=["quantity_returned", "return_quantity", "returned_by", "returned_at"])
    _refresh_status(locked.reservation)
    return locked


@transaction.atomic
def write_off_shoot_quantity(*, item, quantity, reason, user):
    if not _owner(user):
        raise PermissionError("Only an Owner can write off shoot inventory.")
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError({"reason": "A write-off reason is required."})
    locked = ShootReservationItem.objects.select_for_update().get(pk=item.pk)
    remaining = locked.quantity_reserved - locked.quantity_returned - locked.quantity_written_off
    if quantity <= 0 or quantity > remaining:
        raise ValidationError(f"Write-off quantity must be between 1 and {remaining}.")
    if locked.reservation.status not in (ShootReservation.Status.PLANNED, ShootReservation.Status.ACTIVE):
        raise ValidationError("Only an active or planned reservation can be resolved.")
    from .services import post_movement
    post_movement(
        variant=locked.variant, location=locked.source_location, quantity=-quantity,
        movement_type=StockMovement.Type.ADJUSTMENT, user=user,
        note=f"Shoot write-off reservation {locked.reservation_id}: {reason[:170]}",
        ignore_shoot_reservations=True,
    )
    locked.quantity_written_off += quantity
    locked.write_off_quantity = 0
    locked.write_off_reason = reason
    locked.written_off_by = user
    locked.written_off_at = timezone.now()
    locked.save(update_fields=["quantity_written_off", "write_off_quantity", "write_off_reason", "written_off_by", "written_off_at"])
    _refresh_status(locked.reservation)
    return locked


def _refresh_status(reservation):
    if all(line.quantity_returned + line.quantity_written_off >= line.quantity_reserved
           for line in reservation.items.all()):
        reservation.status = ShootReservation.Status.RESOLVED
        reservation.resolved_at = timezone.now()
        reservation.save(update_fields=["status", "resolved_at", "updated_at"])


def _owner(user):
    return bool(user and (user.is_superuser or getattr(user, "is_owner", False)))


# Imported at module load for query helpers and called functions.
from .models import ShootReservation, ShootReservationItem
