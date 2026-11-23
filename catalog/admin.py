from django.contrib import admin
from django.db.models import Sum
from django import forms

def is_owner(request):
    return request.user.is_superuser or getattr(request.user, "is_owner", False)


from .models import (
    Category,
    Color,
    Coupon,
    MarketingSpend,
    PriceRule,
    Product,
    ProductImage,
    ProductVariant,
    Size,
    Supplier,
)


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


class ProductVariantForm(forms.ModelForm):
    class Meta:
        model = ProductVariant
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if getattr(self.instance, "pk", None):
            for name in ("size", "color", "product"):
                if name in self.fields:
                    self.fields[name].disabled = True


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    form = ProductVariantForm
    extra = 1
    fields = ("size", "color", "list_price", "cost_price", "sku", "reorder_level", "is_active")
    readonly_fields = ("sku",)


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "phone", "is_active")
    search_fields = ("code", "name")

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.code_is_locked():
            return ("code",)
        return ()


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "parent", "is_active")


@admin.register(Size)
class SizeAdmin(admin.ModelAdmin):
    list_display = ("code", "label", "sort_order")
    ordering = ("sort_order", "code")

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.code_is_locked():
            return ("code",)
        return ()


@admin.register(Color)
class ColorAdmin(admin.ModelAdmin):
    list_display = ("code", "label", "hex_value")

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.code_is_locked():
            return ("code",)
        return ()


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "supplier", "product_code", "vat_rate", "marketing_budget", "marketing_spent", "packaging_cost", "is_published", "is_active")
    list_filter = ("supplier", "category", "is_published", "is_active")
    search_fields = ("name", "product_code")
    readonly_fields = ("marketing_spent",)
    inlines = [ProductVariantInline, ProductImageInline]
    actions = ["rebuild_marketing_spent"]

    def get_readonly_fields(self, request, obj=None):
        fields = [*super().get_readonly_fields(request, obj), "marketing_spent"]
        if obj and obj.codes_are_locked():
            fields.extend(["product_code", "supplier"])
        if not is_owner(request):
            fields.append("marketing_budget")
        return fields

    @admin.action(description="Rebuild marketing spent from the spend log")
    def rebuild_marketing_spent(self, request, queryset):
        for product in queryset:
            total = product.marketing_spends.aggregate(total=Sum("amount"))["total"] or 0
            product.marketing_spent = total
            product.save(update_fields=["marketing_spent", "updated_at"])
        self.message_user(request, f"Rebuilt marketing spent for {queryset.count()} product(s).")


@admin.register(ProductVariant)
class ProductVariantAdmin(admin.ModelAdmin):
    form = ProductVariantForm
    list_display = ("sku", "product", "size", "color", "list_price", "cost_price", "sku_overridden", "is_active")
    list_filter = ("size", "color", "is_active", "sku_overridden")
    search_fields = ("sku", "product__name")
    readonly_fields = ("sku", "sku_overridden")


@admin.register(PriceRule)
class PriceRuleAdmin(admin.ModelAdmin):
    list_display = ("name", "label", "kind", "value", "starts_at", "ends_at", "is_active")
    list_filter = ("label", "kind", "is_active")


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ("code", "kind", "value", "starts_at", "ends_at", "is_active")
    search_fields = ("code",)


@admin.register(MarketingSpend)
class MarketingSpendAdmin(admin.ModelAdmin):
    list_display = ("product", "location", "amount", "note", "recorded_by", "created_at")
    list_filter = ("created_at",)
    exclude = ("recorded_by",)
    def has_change_permission(self, request, obj=None):
        return False
    def save_model(self, request, obj, form, change):
        if not change:
            obj.recorded_by = request.user
        super().save_model(request, obj, form, change)
