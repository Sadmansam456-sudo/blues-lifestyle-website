import csv
import hashlib

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Sum
from django.http import HttpResponse
from django.template.response import TemplateResponse
from django.urls import path
from django.utils import timezone

from .campaigns import CampaignVariant, CampaignVariantAllocation, MarketingCampaign
from .imports import HEADERS, apply_catalog_csv, preview_catalog_csv
from .models import (
    CatalogImportBatch, Category, Color, Coupon, MarketingSpend, PriceRule,
    Product, ProductImage, ProductSizeBudget, ProductVariant, Size, Supplier,
)


def is_owner(request):
    return request.user.is_superuser or getattr(request.user, "is_owner", False)


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = ("color", "image", "sort_order", "is_primary")


class ProductVariantForm(forms.ModelForm):
    class Meta:
        model = ProductVariant
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            for name in ("size", "color", "product"):
                if name in self.fields:
                    self.fields[name].disabled = True


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    form = ProductVariantForm
    extra = 0
    fields = ("size", "color", "list_price", "cost_price", "sku", "reorder_level", "is_active")
    readonly_fields = ("sku", "list_price", "cost_price")


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "phone", "is_active")
    search_fields = ("code", "name")

    def get_readonly_fields(self, request, obj=None):
        return ("code",) if obj and obj.code_is_locked() else ()


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "parent", "marketing_budget", "marketing_remaining", "is_active")
    readonly_fields = ("marketing_remaining",)

    @admin.display(description="Marketing remaining")
    def marketing_remaining(self, obj):
        return obj.marketing_remaining

    def save_model(self, request, obj, form, change):
        if not is_owner(request):
            obj.marketing_budget = 0
        super().save_model(request, obj, form, change)

    def has_change_permission(self, request, obj=None):
        return is_owner(request)

    def has_add_permission(self, request):
        return is_owner(request)


@admin.register(Size)
class SizeAdmin(admin.ModelAdmin):
    list_display = ("code", "label", "sort_order")
    ordering = ("sort_order", "code")

    def get_readonly_fields(self, request, obj=None):
        return ("code",) if obj and obj.code_is_locked() else ()


@admin.register(Color)
class ColorAdmin(admin.ModelAdmin):
    list_display = ("code", "label", "hex_value")

    def get_readonly_fields(self, request, obj=None):
        return ("code",) if obj and obj.code_is_locked() else ()


class ProductEntryForm(forms.ModelForm):
    sizes = forms.ModelMultipleChoiceField(
        queryset=Size.objects.all(), required=False,
        widget=forms.SelectMultiple(attrs={"size": 1, "class": "vSelectMultiple"}),
    )
    colors = forms.ModelMultipleChoiceField(
        queryset=Color.objects.all(), required=False,
        widget=forms.SelectMultiple(attrs={"size": 1, "class": "vSelectMultiple"}),
    )

    class Meta:
        model = Product
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            variants = self.instance.variants.all()
            self.fields["sizes"].initial = variants.values_list("size_id", flat=True).distinct()
            self.fields["colors"].initial = variants.values_list("color_id", flat=True).distinct()


class ProductSizeBudgetInline(admin.TabularInline):
    model = ProductSizeBudget
    extra = 0
    fields = ("size", "amount")

    readonly_fields = ("marketing_spent", "marketing_remaining")

    @admin.display(description="Allocated campaign spend")
    def marketing_spent(self, obj):
        return obj.marketing_spent

    @admin.display(description="Remaining")
    def marketing_remaining(self, obj):
        return obj.marketing_remaining

    def has_add_permission(self, request, obj=None):
        return is_owner(request)

    def has_change_permission(self, request, obj=None):
        return is_owner(request)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    form = ProductEntryForm
    list_display = ("name", "supplier", "product_code", "marketing_budget", "marketing_spent", "marketing_remaining", "packaging_cost", "is_published", "is_active")
    list_filter = ("supplier", "category", "is_published", "is_active")
    search_fields = ("name", "product_code")
    readonly_fields = ("marketing_spent", "marketing_remaining")
    inlines = [ProductSizeBudgetInline, ProductImageInline]
    actions = ["rebuild_marketing_spent"]

    def get_urls(self):
        return [path("export-catalog.csv", self.admin_site.admin_view(self.export_catalog), name="catalog_export")] + super().get_urls()

    @admin.display(description="Marketing remaining")
    def marketing_remaining(self, obj):
        return obj.marketing_remaining

    def export_catalog(self, request):
        if not is_owner(request):
            raise PermissionDenied
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="catalog-export.csv"'
        response.write("\ufeff")
        writer = csv.writer(response)
        writer.writerow(HEADERS)
        variants = ProductVariant.objects.select_related("product__supplier", "product__category", "size", "color").order_by("product__product_code", "color__code", "size__sort_order")
        exported = set()
        for variant in variants.iterator(chunk_size=500):
            product = variant.product
            exported.add(product.pk)
            writer.writerow([product.supplier.code, product.product_code, product.name, product.category.name,
                             product.description, product.style_keyword, product.marketing_budget,
                             product.packaging_cost, product.default_list_price, product.default_cost_price,
                             variant.size.code, variant.color.code, variant.list_price, variant.cost_price,
                             variant.is_active])
        for product in Product.objects.exclude(pk__in=exported).select_related("supplier", "category").iterator(chunk_size=500):
            writer.writerow([product.supplier.code, product.product_code, product.name, product.category.name,
                             product.description, product.style_keyword, product.marketing_budget,
                             product.packaging_cost, product.default_list_price, product.default_cost_price,
                             "", "", "", "", product.is_active])
        return response

    def get_readonly_fields(self, request, obj=None):
        fields = [*super().get_readonly_fields(request, obj)]
        if obj and obj.codes_are_locked():
            fields.extend(["product_code", "supplier"])
        if not is_owner(request):
            fields.append("marketing_budget")
        return fields

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        product = form.instance
        for size in form.cleaned_data.get("sizes", ()):
            for color in form.cleaned_data.get("colors", ()):
                ProductVariant.objects.get_or_create(
                    product=product, size=size, color=color,
                    defaults={"list_price": product.default_list_price, "cost_price": product.default_cost_price},
                )

    @admin.action(description="Rebuild marketing spent from the spend log")
    def rebuild_marketing_spent(self, request, queryset):
        for product in queryset:
            amount = product.marketing_spends.aggregate(total=Sum("amount"))["total"] or 0
            product.marketing_spent = amount
            product.save(update_fields=["marketing_spent", "updated_at"])


@admin.register(ProductVariant)
class ProductVariantAdmin(admin.ModelAdmin):
    form = ProductVariantForm
    list_display = ("sku", "product", "size", "color", "list_price", "cost_price", "is_active")
    list_filter = ("size", "color", "is_active")
    search_fields = ("sku", "product__name")
    readonly_fields = ("sku", "sku_overridden", "list_price", "cost_price")


@admin.register(ProductSizeBudget)
class ProductSizeBudgetAdmin(admin.ModelAdmin):
    list_display = ("product", "size", "amount", "marketing_spent", "marketing_remaining")
    readonly_fields = ("marketing_spent", "marketing_remaining", "created_by", "updated_at")

    @admin.display(description="Spend to date")
    def marketing_spent(self, obj):
        return obj.marketing_spent

    @admin.display(description="Budget remaining")
    def marketing_remaining(self, obj):
        return obj.marketing_remaining

    def has_module_permission(self, request):
        return is_owner(request)

    def has_add_permission(self, request):
        return is_owner(request)

    def has_change_permission(self, request, obj=None):
        return is_owner(request)

    def save_model(self, request, obj, form, change):
        if not is_owner(request):
            raise PermissionDenied
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


class CampaignVariantInline(admin.TabularInline):
    model = CampaignVariant
    extra = 1


@admin.register(MarketingCampaign)
class MarketingCampaignAdmin(admin.ModelAdmin):
    list_display = ("name", "platform", "status", "scheduled_at", "actual_total", "allocation_finalized_at")
    list_filter = ("platform", "status")
    inlines = [CampaignVariantInline]
    readonly_fields = ("created_by", "created_at", "allocation_finalized_at", "actual_total")
    actions = ["finalize_selected_allocations"]

    def get_urls(self):
        custom = [path("financial-breakdown/", self.admin_site.admin_view(self.financial_breakdown), name="marketing_financial_breakdown")]
        return custom + super().get_urls()

    def financial_breakdown(self, request):
        if not is_owner(request):
            raise PermissionDenied
        report = marketing_budget_report()
        return TemplateResponse(request, "admin/marketing_financial_breakdown.html", {"report": report})

    @admin.display(description="Actual cost")
    def actual_total(self, obj):
        return obj.actual_total

    def has_module_permission(self, request):
        return is_owner(request)

    def has_view_permission(self, request, obj=None):
        return is_owner(request)

    def has_add_permission(self, request):
        return is_owner(request)

    def has_change_permission(self, request, obj=None):
        return is_owner(request) and not (obj and obj.allocation_finalized_at)

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if not is_owner(request):
            raise PermissionDenied
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    @admin.action(description="Finalize actual costs and snapshot equal per-variant allocations")
    def finalize_selected_allocations(self, request, queryset):
        if not is_owner(request):
            raise PermissionDenied
        for campaign in queryset.select_related().filter(allocation_finalized_at__isnull=True):
            campaign.finalize_allocations(user=request.user)


@admin.register(CampaignVariantAllocation)
class CampaignVariantAllocationAdmin(admin.ModelAdmin):
    list_display = ("campaign", "variant", "snapshot_product", "amount", "finalized_by", "finalized_at")
    readonly_fields = tuple(field.name for field in CampaignVariantAllocation._meta.fields)

    def has_module_permission(self, request):
        return is_owner(request)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MarketingSpend)
class MarketingSpendAdmin(admin.ModelAdmin):
    list_display = ("product", "location", "amount", "note", "recorded_by", "created_at")
    exclude = ("recorded_by",)

    def has_change_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if not is_owner(request):
            raise PermissionDenied
        if not change:
            obj.recorded_by = request.user
        super().save_model(request, obj, form, change)
