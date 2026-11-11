from django.contrib import admin

from inventory.services import record_return

from .models import Invoice, Order, OrderItem, Payment, ReturnItem, SalesReturn


class NoAddDeleteAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    fields = (
        "variant", "quantity", "list_price", "unit_price", "unit_cost",
        "vat_amount", "approval_status", "high_discount_flag",
    )
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0
    can_delete = False
    fields = ("method", "status", "amount", "paid_at")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(NoAddDeleteAdmin):
    """Orders come from the sales screen and checkout, not from this form."""

    list_display = ("order_number", "channel", "location", "customer", "status", "grand_total", "occurred_at")
    list_filter = ("channel", "status", "location")
    search_fields = ("order_number", "contact_phone", "contact_name")
    readonly_fields = (
        "order_number", "channel", "location", "customer", "sold_by",
        "subtotal_ex_vat", "discount_total", "vat_total", "delivery_charge",
        "coupon_discount", "grand_total", "created_at",
    )
    inlines = [OrderItemInline, PaymentInline]


@admin.register(OrderItem)
class OrderItemAdmin(NoAddDeleteAdmin):
    list_display = (
        "order", "variant", "quantity", "unit_price", "unit_cost",
        "discount_pct", "approval_status", "high_discount_flag",
    )
    list_filter = ("approval_status", "high_discount_flag", "order__location")
    search_fields = ("variant__sku", "order__order_number")
    actions = ["approve", "reject"]

    def has_change_permission(self, request, obj=None):
        return False

    def has_approve_permission(self, request):
        return request.user.can_approve_discounts

    @admin.display(description="Discount")
    def discount_pct(self, obj):
        return f"{obj.discount_percent:.0f}%"

    @admin.action(description="Approve selected below-cost sales", permissions=["approve"])
    def approve(self, request, queryset):
        for item in queryset.filter(approval_status=OrderItem.Approval.PENDING):
            item.decide(request.user, True)

    @admin.action(description="Mark selected as not approved", permissions=["approve"])
    def reject(self, request, queryset):
        for item in queryset.filter(approval_status=OrderItem.Approval.PENDING):
            item.decide(request.user, False)


class ReturnItemInline(admin.TabularInline):
    model = ReturnItem
    extra = 0
    can_delete = False

    def get_readonly_fields(self, request, obj=None):
        return ("order_item", "quantity", "condition") if obj else ()


@admin.register(SalesReturn)
class SalesReturnAdmin(admin.ModelAdmin):
    list_display = ("order", "reason", "refund_method", "refund_amount", "created_at")
    inlines = [ReturnItemInline]

    def save_formset(self, request, form, formset, change):
        for item in formset.save(commit=False):
            is_new = item.pk is None
            item.save()
            if is_new:
                record_return(item, item.order_item.order.location, request.user)
        formset.save_m2m()


@admin.register(Invoice)
class InvoiceAdmin(NoAddDeleteAdmin):
    list_display = ("serial_number", "order", "grand_total", "issued_at", "is_cancelled")
    list_filter = ("is_cancelled",)

    def get_readonly_fields(self, request, obj=None):
        editable = {"is_cancelled", "cancel_reason", "cancelled_at"}
        return [f.name for f in self.model._meta.fields if f.name not in editable]
