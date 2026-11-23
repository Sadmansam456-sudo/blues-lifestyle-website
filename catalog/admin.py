import csv
import hashlib

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Sum
from django.http import HttpResponse
from django.urls import path
from django.utils import timezone

def is_owner(request):
    return request.user.is_superuser or getattr(request.user, "is_owner", False)


from .imports import HEADERS, apply_catalog_csv, preview_catalog_csv
from .models import (
    Category,
    Color,
    Coupon,
    MarketingSpend,
    PriceRule,
    Product,
    ProductImage,
    CatalogImportBatch,
    ProductVariant,
    Size,
    Supplier,
)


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


class ProductEntryForm(forms.ModelForm):
    sizes = forms.ModelMultipleChoiceField(queryset=Size.objects.all(), required=False)
    colors = forms.ModelMultipleChoiceField(queryset=Color.objects.all(), required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            variants = self.instance.variants.all()
            self.fields["sizes"].initial = variants.values_list("size_id", flat=True).distinct()
            self.fields["colors"].initial = variants.values_list("color_id", flat=True).distinct()


    class Meta:
        model = Product
        fields = "__all__"


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    form = ProductEntryForm
    list_display = ("name", "supplier", "product_code", "vat_rate", "marketing_budget", "marketing_spent", "packaging_cost", "is_published", "is_active")
    list_filter = ("supplier", "category", "is_published", "is_active")
    search_fields = ("name", "product_code")
    readonly_fields = ("marketing_spent",)
    inlines = [ProductImageInline]
    actions = ["rebuild_marketing_spent"]

    def get_urls(self):
        custom = [path("export-catalog.csv", self.admin_site.admin_view(self.export_catalog), name="catalog_export")]
        return custom + super().get_urls()

    def export_catalog(self, request):
        if not is_owner(request):
            raise PermissionDenied
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="catalog-export.csv"'
        response.write("\ufeff")
        writer = csv.writer(response)
        writer.writerow(HEADERS)
        variants = ProductVariant.objects.select_related(
            "product__supplier", "product__category", "size", "color"
        ).order_by("product__product_code", "color__code", "size__sort_order")
        exported = set()
        for variant in variants.iterator(chunk_size=500):
            p = variant.product
            exported.add(p.pk)
            writer.writerow([p.supplier.code, p.product_code, p.name, p.category.name, p.description,
                             p.style_keyword, p.marketing_budget, p.packaging_cost, p.default_list_price,
                             p.default_cost_price, variant.size.code, variant.color.code, variant.list_price,
                             variant.cost_price, variant.is_active])
        for p in Product.objects.exclude(pk__in=exported).select_related("supplier", "category").iterator(chunk_size=500):
            writer.writerow([p.supplier.code, p.product_code, p.name, p.category.name, p.description,
                             p.style_keyword, p.marketing_budget, p.packaging_cost, p.default_list_price,
                             p.default_cost_price, "", "", "", "", p.is_active])
        return response

    def get_readonly_fields(self, request, obj=None):
        fields = [*super().get_readonly_fields(request, obj), "marketing_spent"]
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
                variant, created = ProductVariant.objects.get_or_create(
                    product=product, size=size, color=color,
                    defaults={"list_price": product.default_list_price, "cost_price": product.default_cost_price},
                )
                if not created:
                    updates = []
                    if variant.list_price != product.default_list_price:
                        variant.list_price = product.default_list_price
                        updates.append("list_price")
                    if variant.cost_price != product.default_cost_price:
                        variant.cost_price = product.default_cost_price
                        updates.append("cost_price")
                    if updates:
                        variant.save(update_fields=updates + ["updated_at"])

        # Shared product prices update all variants; historical order-item snapshots remain unchanged.
        ProductVariant.objects.filter(product=product).exclude(
            list_price=product.default_list_price, cost_price=product.default_cost_price,
        ).update(list_price=product.default_list_price, cost_price=product.default_cost_price)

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


class CatalogImportBatchForm(forms.ModelForm):
    csv_upload = forms.FileField(label="Catalog CSV")

    class Meta:
        model = CatalogImportBatch
        fields = ()


@admin.register(CatalogImportBatch)
class CatalogImportBatchAdmin(admin.ModelAdmin):
    form = CatalogImportBatchForm
    fields = ("csv_upload", "original_name", "content_sha256", "report", "is_applied", "uploaded_by", "uploaded_at", "applied_by", "applied_at")
    list_display = ("original_name", "uploaded_by", "uploaded_at", "is_applied", "applied_by", "applied_at")

    def get_readonly_fields(self, request, obj=None):
        readonly = ("original_name", "content_sha256", "uploaded_by", "uploaded_at", "applied_at", "applied_by", "report", "is_applied")
        return readonly + (("csv_upload",) if obj else ())

    def has_module_permission(self, request):
        return is_owner(request)

    def has_add_permission(self, request):
        return is_owner(request)

    def has_change_permission(self, request, obj=None):
        return is_owner(request)

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if not is_owner(request):
            raise PermissionDenied
        if change:
            raise ValidationError("Import batches cannot be replaced. Upload a new batch.")
        uploaded = form.cleaned_data["csv_upload"]
        if uploaded.size > 10 * 1024 * 1024:
            raise ValidationError("CSV upload exceeds 10 MB.")
        payload = uploaded.read()
        digest = hashlib.sha256(payload).hexdigest()
        if CatalogImportBatch.objects.filter(content_sha256=digest, is_applied=True).exists():
            raise ValidationError("This exact CSV has already been applied.")
        preview = preview_catalog_csv(ContentFile(payload, name=uploaded.name))
        obj.content = payload
        obj.original_name = uploaded.name
        obj.content_sha256 = digest
        obj.uploaded_by = request.user
        obj.report = [preview]
        super().save_model(request, obj, form, change)

    @admin.action(description="Apply selected valid preview batches (explicit apply)")
    def apply_preview(self, request, queryset):
        if not is_owner(request):
            raise PermissionDenied
        applied = 0
        for selected in queryset.values_list("pk", flat=True):
            try:
                with transaction.atomic():
                    batch = CatalogImportBatch.objects.select_for_update().get(pk=selected)
                    if batch.is_applied:
                        continue
                    payload = bytes(batch.content)
                    digest = hashlib.sha256(payload).hexdigest()
                    if digest != batch.content_sha256:
                        raise ValidationError("Uploaded CSV differs from the staged preview.")
                    preview = preview_catalog_csv(ContentFile(payload, name=batch.original_name))
                    if not preview.get("ok"):
                        raise ValidationError(preview.get("errors") or ["CSV validation failed."])
                    result = apply_catalog_csv(ContentFile(payload, name=batch.original_name))
                    batch.is_applied = True
                    batch.applied_by = request.user
                    batch.applied_at = timezone.now()
                    batch.report = [*batch.report, result]
                    batch.save(update_fields=["is_applied", "applied_by", "applied_at", "report"])
                applied += 1
            except ValidationError as exc:
                self.message_user(request, f"Batch {selected}: {exc}", messages.ERROR)
        if applied:
            self.message_user(request, f"Applied {applied} catalog batch(es).")

    actions = ["apply_preview"]
