from django.contrib import admin, messages
from .services import InsufficientStock, receive_transfer, send_transfer


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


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
        for t in queryset.filter(status=StockTransfer.Status.DRAFT):
            try:
                send_transfer(t, request.user)
            except InsufficientStock as exc:
                self.message_user(request, str(exc), messages.ERROR)

    @admin.action(description="Receive selected in-transit transfers (puts stock in)")
    def receive_selected(self, request, queryset):
        for t in queryset.filter(status=StockTransfer.Status.IN_TRANSIT):
            receive_transfer(t, request.user)