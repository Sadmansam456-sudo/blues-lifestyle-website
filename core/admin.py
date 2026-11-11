from django.contrib import admin

from .models import AuditLog, BusinessSettings, ImportLog, OwnerNotification


@admin.register(BusinessSettings)
class BusinessSettingsAdmin(admin.ModelAdmin):
    list_display = ("business_name", "bin_number", "high_discount_percent", "default_vat_rate")

    def has_add_permission(self, request):
        return not BusinessSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(OwnerNotification)
class OwnerNotificationAdmin(admin.ModelAdmin):
    list_display = ("kind", "message", "is_read", "created_at")
    list_filter = ("kind", "is_read")
    readonly_fields = ("kind", "order_item", "message", "created_at")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("action", "model_label", "object_id", "user", "created_at")
    readonly_fields = ("user", "action", "model_label", "object_id", "changes", "created_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ImportLog)
class ImportLogAdmin(admin.ModelAdmin):
    list_display = ("kind", "filename", "rows_ok", "rows_failed", "committed", "created_at")
    readonly_fields = ("kind", "filename", "user", "rows_ok", "rows_failed", "committed", "report", "created_at")
