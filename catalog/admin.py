from django.contrib import admin
from django.db.models import Sum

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


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 1
    fields = ("size", "color", "list_price", "cost_price", "sku", "reorder_level", "is_active")
    readonly_fields = ("sku",)


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "phone", "is_active")
    search_fields = ("code", "name")


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "parent", "is_active")


@admin.register(Size)
class SizeAdmin(admin.ModelAdmin):
    list_display = ("code", "label", "sort_order")
    ordering = ("sort_order", "code")


@admin.register(Color)
class ColorAdmin(admin.ModelAdmin):
    list_display = ("code", "label", "hex_value")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "supplier", "product_code", "vat_rate", "marketing_budget", "marketing_spent", "is_published", "is_active")
    list_filter = ("supplier", "category", "is_published", "is_active")
    search_fields = ("name", "product_code")
    readonly_fields = ("marketing_spent",)
    inlines = [ProductVariantInline, ProductImageInline]
    actions = ["rebuild_marketing_spent"]

    @admin.action(description="Rebuild marketing spent from the spend log")
    def rebuild_marketing_spent(self, request, queryset):
        for product in queryset:
            total = product.marketingspend_set.aggregate(total=Sum("amount"))["total"] or 0
            product.marketing_spent = total
            product.save(update_fields=["marketing_spent", "updated_at"])
        self.message_user(request, f"Rebuilt marketing spent for {queryset.count()} product(s).")


@admin.register(ProductVariant)
class ProductVariantAdmin(admin.ModelAdmin):
    list_display = ("sku", "product", "size", "color", "list_price", "cost_price", "is_active")
    list_filter = ("size", "color", "is_active")
    search_fields = ("sku", "product__name")
    readonly_fields = ("sku",)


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

    def save_model(self, request, obj, form, change):
        if not change:
            obj.recorded_by = request.user
        super().save_model(request, obj, form, change)
