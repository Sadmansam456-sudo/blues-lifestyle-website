from django.contrib import admin

from inventory.services import record_return

from .models import Delivery, Invoice, Order, OrderItem, Payment, PaymentEditLog, ReturnItem, SalesReturn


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
    fields = ("method", "status", "amount", "fee_amount", "bkash_trx_id", "paid_at", "recorded_by", "updated_by")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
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
        "packing_cost", "other_fees", "coupon_discount", "grand_total", "created_at",
    )
    inlines = [OrderItemInline, PaymentInline]



@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("order", "method", "status", "amount", "fee_amount", "paid_at", "recorded_by", "updated_by", "updated_at")
    readonly_fields = ("recorded_by", "updated_by", "created_at", "updated_at")

    def _is_owner(self, request):
        return request.user.is_superuser or getattr(request.user, "is_owner", False)

    def has_add_permission(self, request):
        return self._is_owner(request) or request.user.can_sell

    def has_change_permission(self, request, obj=None):
        if self._is_owner(request) or obj is None:
            return self._is_owner(request) or request.user.can_sell
        return bool(request.user.can_sell and obj.order.status in (
            Order.Status.PENDING, Order.Status.CONFIRMED, Order.Status.DISPATCHED,
        ))

    def has_delete_permission(self, request, obj=None):
        return False

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "order" and not self._is_owner(request):
            kwargs["queryset"] = Order.objects.filter(status__in=(
                Order.Status.PENDING, Order.Status.CONFIRMED, Order.Status.DISPATCHED,
            ))
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        from django.db import transaction
        before = {}
        if change:
            old = Payment.objects.get(pk=obj.pk)
            before = {field: str(getattr(old, field)) for field in form.changed_data}
        else:
            obj.recorded_by = request.user
        obj.updated_by = request.user
        with transaction.atomic():
            super().save_model(request, obj, form, change)
            after = {field: str(getattr(obj, field)) for field in form.changed_data}
            PaymentEditLog.objects.create(
                payment=obj, user=request.user, action="edited" if change else "created",
                changes={field: {"before": before.get(field), "after": after[field]} for field in after},
            )

@admin.register(PaymentEditLog)
class PaymentEditLogAdmin(admin.ModelAdmin):
    list_display = ("payment", "action", "user", "created_at")
    readonly_fields = ("payment", "user", "action", "changes", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_module_permission(self, request):
        return request.user.is_superuser or getattr(request.user, "is_owner", False)


@admin.register(Delivery)
class DeliveryAdmin(admin.ModelAdmin):
    list_display = ("order", "courier", "charge", "courier_cost", "courier_processing_fee", "consignment_id", "status")
    readonly_fields = ("created_at", "updated_at")

    def has_add_permission(self, request):
        return request.user.is_superuser or getattr(request.user, "is_owner", False) or request.user.can_sell

    def has_change_permission(self, request, obj=None):
        is_owner = request.user.is_superuser or getattr(request.user, "is_owner", False)
        if is_owner or obj is None:
            return is_owner or request.user.can_sell
        return bool(request.user.can_sell and obj.order.status in (
            Order.Status.PENDING, Order.Status.CONFIRMED, Order.Status.DISPATCHED,
        ))

    def has_delete_permission(self, request, obj=None):
        return False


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
