from django.contrib import admin, messages

from .models import (
    Location,
    PurchaseOrder,
    PurchaseOrderItem,
    StockLevel,
    StockMovement,
    StockTransfer,
    StockTransferItem,
)
from .services import InsufficientStock, receive_transfer, send_transfer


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


@admin.register(PurchaseOrder)
class PurchaseOrderAdmin(admin.ModelAdmin):
    list_display = ("po_number", "supplier", "location", "status", "ordered_at")
    list_filter = ("status", "supplier")
    inlines = [PurchaseOrderItemInline]

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
