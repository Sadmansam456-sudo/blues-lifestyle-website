from django.contrib import admin, messages

from .models import (
    Location,
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderDeletionLog,
    StockLevel,
    StockMovement,
    StockTransfer,
    StockTransferItem,
)
from .services import InsufficientStock, receive_purchase_order, receive_transfer, send_transfer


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
    readonly_fields = ("event_marketing_spent",)

    def get_readonly_fields(self, request, obj=None):
        fields = [*super().get_readonly_fields(request, obj), "event_marketing_spent"]
        if not (request.user.is_superuser or getattr(request.user, "is_owner", False)):
            fields.append("event_marketing_budget")
        return fields


@admin.register(StockLevel)
class StockLevelAdmin(ReadOnlyAdmin):
    list_display = ("variant", "location", "quantity", "updated_at")
    list_filter = ("location",)
    search_fields = ("variant__sku",)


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
        sent = 0
        for transfer in queryset.filter(status=StockTransfer.Status.DRAFT):
            try:
                send_transfer(transfer, request.user)
                sent += 1
            except InsufficientStock as exc:
                self.message_user(request, str(exc), messages.ERROR)
        if sent:
            self.message_user(request, f"Sent {sent} transfer(s).")

    @admin.action(description="Receive selected in-transit transfers (puts stock in)")
    def receive_selected(self, request, queryset):
        count = 0
        for transfer in queryset.filter(status=StockTransfer.Status.IN_TRANSIT):
            receive_transfer(transfer, request.user)
            count += 1
        if count:
            self.message_user(request, f"Received {count} transfer(s).")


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

    def _owner(self, request):
        return request.user.is_superuser or getattr(request.user, "is_owner", False)

    def has_delete_permission(self, request, obj=None):
        if not self._owner(request):
            return False
        if obj is None:
            return True
        return obj.status == PurchaseOrder.Status.DRAFT and not obj.items.filter(quantity_received__gt=0).exists()

    def delete_model(self, request, obj):
        from django.core.exceptions import PermissionDenied
        from django.db import transaction
        if not self.has_delete_permission(request, obj):
            raise PermissionDenied("Only an Owner may delete an unreceived draft purchase order.")
        with transaction.atomic():
            obj.delete(deleted_by=request.user)

    def delete_queryset(self, request, queryset):
        from django.core.exceptions import PermissionDenied
        from django.db import transaction
        if not self._owner(request):
            raise PermissionDenied
        with transaction.atomic():
            orders = list(queryset.select_for_update().prefetch_related("items__variant", "supplier", "location"))
            if any(po.status != PurchaseOrder.Status.DRAFT or any(item.quantity_received for item in po.items.all())
                   for po in orders):
                raise PermissionDenied("Only unreceived draft purchase orders can be deleted.")
            for po in orders:
                self.delete_model(request, po)

    @admin.action(description="Receive remaining quantities into stock")
    def receive_remaining(self, request, queryset):
        done = 0
        for po in queryset.exclude(status=PurchaseOrder.Status.CANCELLED):
            received = {}
            for item in po.items.all():
                left = item.quantity_ordered - item.quantity_received
                if left > 0:
                    received[item.id] = left
            if not received:
                continue
            try:
                receive_purchase_order(po, received, request.user)
                done += 1
            except ValueError as exc:
                self.message_user(request, str(exc), messages.ERROR)
        if done:
            self.message_user(request, f"Received stock for {done} purchase order(s). Check Stock levels.")
        elif not queryset.exists():
            self.message_user(request, "Nothing selected.", messages.WARNING)
        else:
            self.message_user(request, "Nothing left to receive.", messages.WARNING)


@admin.register(PurchaseOrderDeletionLog)
class PurchaseOrderDeletionLogAdmin(admin.ModelAdmin):
    list_display = ("po_number", "deleted_by", "deleted_at")
    readonly_fields = ("po_number", "deleted_by", "deleted_at", "snapshot")

    def has_module_permission(self, request):
        return request.user.is_superuser or getattr(request.user, "is_owner", False)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
