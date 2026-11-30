from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from .models import (
    Location, PurchaseOrder, PurchaseOrderDeletionLog, PurchaseOrderItem,
    ShootReservation, ShootReservationItem, StockLevel, StockMovement,
    StockTransfer, StockTransferItem,
)
from .services import InsufficientStock, receive_purchase_order, receive_transfer, send_transfer
from .shoots import available_quantity, confirm_shoot_return, reserve_for_shoot, write_off_shoot_quantity


def owner(request):
    return request.user.is_superuser or getattr(request.user, "is_owner", False)


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "location_type", "event_start", "event_end", "is_active")
    list_filter = ("location_type", "is_active")

    def get_readonly_fields(self, request, obj=None):
        fields = [*super().get_readonly_fields(request, obj), "event_marketing_spent"]
        if not owner(request):
            fields.append("event_marketing_budget")
        return fields


@admin.register(StockLevel)
class StockLevelAdmin(ReadOnlyAdmin):
    list_display = ("variant", "location", "quantity", "reserved", "available", "updated_at")
    list_filter = ("location",)
    search_fields = ("variant__sku",)

    @admin.display(description="Reserved for shoots")
    def reserved(self, obj):
        from .shoots import reserved_quantity
        return reserved_quantity(variant=obj.variant, location=obj.location)

    @admin.display(description="Available")
    def available(self, obj):
        return obj.quantity - self.reserved(obj)


@admin.register(StockMovement)
class StockMovementAdmin(ReadOnlyAdmin):
    list_display = ("variant", "location", "quantity", "movement_type", "occurred_at", "created_by")
    list_filter = ("movement_type", "location")
    search_fields = ("variant__sku",)


class StockTransferItemInline(admin.TabularInline):
    model = StockTransferItem
    extra = 1


@admin.register(StockTransfer)
class StockTransferAdmin(admin.ModelAdmin):
    list_display = ("id", "from_location", "to_location", "status", "sent_at", "received_at")
    list_filter = ("status",)
    inlines = [StockTransferItemInline]
    readonly_fields = ("status", "sent_at", "received_at", "created_by")
    actions = ["send_selected", "receive_selected"]

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    @admin.action(description="Send selected drafts (takes stock out)")
    def send_selected(self, request, queryset):
        for transfer in queryset.filter(status=StockTransfer.Status.DRAFT):
            try:
                send_transfer(transfer, request.user)
            except InsufficientStock as exc:
                self.message_user(request, str(exc), messages.ERROR)

    @admin.action(description="Receive selected in-transit transfers (puts stock in)")
    def receive_selected(self, request, queryset):
        for transfer in queryset.filter(status=StockTransfer.Status.IN_TRANSIT):
            receive_transfer(transfer, request.user)


class PurchaseOrderItemInline(admin.TabularInline):
    model = PurchaseOrderItem
    extra = 1
    fields = ("variant", "quantity_ordered", "unit_cost", "quantity_received")
    readonly_fields = ("quantity_received",)


@admin.register(PurchaseOrder)
class PurchaseOrderAdmin(admin.ModelAdmin):
    list_display = ("po_number", "supplier", "location", "status", "ordered_at")
    list_filter = ("status", "supplier")
    inlines = [PurchaseOrderItemInline]
    readonly_fields = ("status", "created_by")
    actions = ["receive_remaining"]

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
            if not obj.status:
                obj.status = PurchaseOrder.Status.DRAFT
        super().save_model(request, obj, form, change)

    def has_delete_permission(self, request, obj=None):
        return bool(owner(request) and obj is not None and obj.status == PurchaseOrder.Status.DRAFT
                    and not obj.items.filter(quantity_received__gt=0).exists())

    def delete_model(self, request, obj):
        if not self.has_delete_permission(request, obj):
            raise PermissionDenied("Only Owners can delete unreceived draft POs.")
        with transaction.atomic():
            obj.delete(deleted_by=request.user)

    def delete_queryset(self, request, queryset):
        if not owner(request):
            raise PermissionDenied
        with transaction.atomic():
            orders = list(queryset.select_for_update().prefetch_related("items", "supplier", "location"))
            if any(po.status != PurchaseOrder.Status.DRAFT or any(item.quantity_received for item in po.items.all()) for po in orders):
                raise PermissionDenied("Only unreceived draft POs may be deleted.")
            for po in orders:
                po.delete(deleted_by=request.user)

    @admin.action(description="Receive remaining quantities into stock")
    def receive_remaining(self, request, queryset):
        for po in queryset.exclude(status=PurchaseOrder.Status.CANCELLED):
            received = {item.id: item.quantity_ordered-item.quantity_received for item in po.items.all()
                        if item.quantity_ordered > item.quantity_received}
            try:
                receive_purchase_order(po, received, request.user)
            except ValueError as exc:
                self.message_user(request, str(exc), messages.ERROR)


@admin.register(PurchaseOrderDeletionLog)
class PurchaseOrderDeletionLogAdmin(ReadOnlyAdmin):
    list_display = ("po_number", "deleted_by", "deleted_at")
    readonly_fields = ("po_number", "deleted_by", "deleted_at", "snapshot")

    def has_module_permission(self, request):
        return owner(request)


class ShootReservationItemInline(admin.TabularInline):
    model = ShootReservationItem
    extra = 1
    fields = ("variant", "source_location", "quantity_reserved", "due_at", "return_quantity", "write_off_quantity", "quantity_returned", "quantity_written_off")
    readonly_fields = ("quantity_returned", "quantity_written_off")


@admin.register(ShootReservation)
class ShootReservationAdmin(admin.ModelAdmin):
    list_display = ("name", "scheduled_at", "status", "created_by", "created_at")
    list_filter = ("status", "scheduled_at")
    inlines = [ShootReservationItemInline]
    readonly_fields = ("created_by", "resolved_at", "created_at", "updated_at")
    actions = ["mark_active"]

    def has_module_permission(self, request):
        return owner(request)

    def has_add_permission(self, request):
        return owner(request)

    def has_change_permission(self, request, obj=None):
        return owner(request)

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if not owner(request):
            raise PermissionDenied
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    def save_formset(self, request, form, formset, change):
        if formset.model is not ShootReservationItem:
            return super().save_formset(request, form, formset, change)
        if not owner(request):
            raise PermissionDenied
        for item_form in formset.forms:
            item = item_form.instance
            if not item_form.has_changed() or item_form.cleaned_data.get("DELETE", False):
                continue
            if item._state.adding:
                reservation = form.instance
                item.reservation = reservation
                reserve_for_shoot(reservation=reservation, variant=item.variant, location=item.source_location,
                                  quantity=item.quantity_reserved)
            else:
                if item_form.changed_data:
                    raise ValidationError("Reserved shoot lines cannot be edited; add a separate line or resolve this one.")
        formset.save_m2m()

    @admin.action(description="Mark selected shoots active")
    def mark_active(self, request, queryset):
        if not owner(request):
            raise PermissionDenied
        queryset.filter(status=ShootReservation.Status.PLANNED).update(status=ShootReservation.Status.ACTIVE)


@admin.register(ShootReservationItem)
class ShootReservationItemAdmin(admin.ModelAdmin):
    list_display = ("reservation", "variant", "source_location", "quantity_reserved", "quantity_returned", "quantity_written_off", "available_now", "due_at")
    readonly_fields = ("reservation", "variant", "source_location", "quantity_reserved", "due_at", "quantity_returned", "returned_by", "returned_at", "quantity_written_off", "write_off_reason", "written_off_by", "written_off_at")
    actions = ["confirm_full_return", "write_off_full_remaining"]

    def has_module_permission(self, request):
        return owner(request)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return owner(request)

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if not owner(request):
            raise PermissionDenied
        if not change:
            raise ValidationError("Create shoot lines from the reservation form.")
        if "return_quantity" in form.changed_data and "write_off_quantity" in form.changed_data:
            raise ValidationError("Set either a return quantity or a write-off quantity, not both at once.")
        super().save_model(request, obj, form, change)

    @admin.action(description="Confirm selected item returns (enter quantity in return_quantity field)")
    def confirm_full_return(self, request, queryset):
        if not owner(request):
            raise PermissionDenied
        for item in queryset:
            remaining = item.quantity_reserved-item.quantity_returned-item.quantity_written_off
            quantity = item.return_quantity or remaining
            if remaining and quantity:
                confirm_shoot_return(item=item, quantity=quantity, user=request.user)

    @admin.action(description="Write off selected remaining shoot stock using each line's required reason")
    def write_off_full_remaining(self, request, queryset):
        if not owner(request):
            raise PermissionDenied
        for item in queryset:
            remaining = item.quantity_reserved-item.quantity_returned-item.quantity_written_off
            reason = (item.write_off_reason or "").strip()
            quantity = item.write_off_quantity or remaining
            if remaining:
                if not reason:
                    self.message_user(request, f"Enter a write-off reason on {item} before using this action.", messages.ERROR)
                    continue
                try:
                    write_off_shoot_quantity(item=item, quantity=quantity, reason=reason, user=request.user)
                    self.message_user(request, f"Wrote off {remaining} unit(s) for {item.variant.sku}.")
                except (ValidationError, ValueError) as exc:
                    self.message_user(request, str(exc), messages.ERROR)

    @admin.display(description="Available now")
    def available_now(self, obj):
        return available_quantity(variant=obj.variant, location=obj.source_location)
