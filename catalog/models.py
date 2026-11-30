from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import IntegrityError, models, transaction
from django.db.models import Q
from django.utils import timezone

from core.models import ActiveModel, Channel
from core.utils import money

CODE_VALIDATOR = RegexValidator(
    r"^[A-Z0-9]{1,20}$", "Use 1 to 20 capital letters or digits. No dashes or spaces."
)
PRICE = dict(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0"))])


class UpperCodeField(models.CharField):
    """Code stored in capitals so SKUs are always consistent."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("max_length", 20)
        kwargs.setdefault("validators", [CODE_VALIDATOR])
        super().__init__(*args, **kwargs)

    def pre_save(self, model_instance, add):
        value = (getattr(model_instance, self.attname) or "").strip().upper()
        setattr(model_instance, self.attname, value)
        return value


class Supplier(ActiveModel):
    name = models.CharField(max_length=120)
    code = UpperCodeField(unique=True)
    phone = models.CharField(max_length=30, blank=True)
    notes = models.TextField(blank=True)

    def clean(self):
        self._reject_locked_code_change()

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        if update_fields is None or "code" in update_fields:
            self._reject_locked_code_change()
        super().save(*args, **kwargs)

    def code_is_locked(self):
        return bool(self.pk) and ProductVariant.objects.filter(product__supplier_id=self.pk).exists()

    def _reject_locked_code_change(self):
        if not self.code_is_locked():
            return
        old = Supplier.objects.filter(pk=self.pk).values_list("code", flat=True).first()
        new = (self.code or "").strip().upper()
        if old and old != new:
            raise ValidationError({"code": "This supplier code is already used in a SKU and cannot change."})

    def __str__(self):
        return f"{self.code} - {self.name}"


class Category(ActiveModel):
    name = models.CharField(max_length=80, unique=True)
    marketing_budget = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")

    class Meta:
        verbose_name_plural = "categories"

    @property
    def marketing_remaining(self):
        from .campaigns import marketing_scope_spent
        return self.marketing_budget - marketing_scope_spent(category=self)

    def __str__(self):
        return self.name


class Size(models.Model):
    code = UpperCodeField(unique=True)
    label = models.CharField(max_length=40)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "code"]

    def clean(self):
        self._reject_locked_code_change()

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        if update_fields is None or "code" in update_fields:
            self._reject_locked_code_change()
        super().save(*args, **kwargs)

    def code_is_locked(self):
        return bool(self.pk) and ProductVariant.objects.filter(size_id=self.pk).exists()

    def _reject_locked_code_change(self):
        if not self.code_is_locked():
            return
        old = Size.objects.filter(pk=self.pk).values_list("code", flat=True).first()
        new = (self.code or "").strip().upper()
        if old and old != new:
            raise ValidationError({"code": "This size code is already used in a SKU and cannot change."})

    def __str__(self):
        return self.label


class Color(models.Model):
    code = UpperCodeField(unique=True)
    label = models.CharField(max_length=40)
    hex_value = models.CharField(max_length=7, blank=True, help_text="Optional, e.g. #000000")

    class Meta:
        ordering = ["label"]

    def clean(self):
        self._reject_locked_code_change()

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        if update_fields is None or "code" in update_fields:
            self._reject_locked_code_change()
        super().save(*args, **kwargs)

    def code_is_locked(self):
        return bool(self.pk) and ProductVariant.objects.filter(color_id=self.pk).exists()

    def _reject_locked_code_change(self):
        if not self.code_is_locked():
            return
        old = Color.objects.filter(pk=self.pk).values_list("code", flat=True).first()
        new = (self.code or "").strip().upper()
        if old and old != new:
            raise ValidationError({"code": "This colour code is already used in a SKU and cannot change."})

    def __str__(self):
        return self.label


class ProductSizeBudget(models.Model):
    product = models.ForeignKey("catalog.Product", on_delete=models.CASCADE, related_name="size_budgets")
    size = models.ForeignKey(Size, on_delete=models.PROTECT, related_name="product_budgets")
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="created_product_size_budgets")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["product", "size"], name="uniq_product_size_budget")]

    def clean(self):
        if self.amount < 0:
            raise ValidationError({"amount": "Budget cannot be negative."})

    @property
    def marketing_spent(self):
        from .campaigns import marketing_scope_spent
        return marketing_scope_spent(product=self.product, size=self.size)

    @property
    def marketing_remaining(self):
        return self.amount - self.marketing_spent

    def __str__(self):
        return f"{self.product} / {self.size}: {self.amount}"


class Product(ActiveModel):
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="products")
    product_code = UpperCodeField()
    name = models.CharField(max_length=160)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    description = models.TextField(blank=True)
    style_keyword = models.CharField(
        max_length=40, blank=True,
        help_text="Optional style note, such as Slim or Polo. Not used in the SKU.",
    )
    vat_rate = models.DecimalField(
        "VAT %", max_digits=5, decimal_places=2, default=Decimal("15.00"),
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
        help_text="Per product. Snapshotted onto each order item.",
    )
    marketing_budget = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    marketing_spent = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    packaging_cost = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"),
                                        help_text="Packaging expense per unit sold; not charged separately to the customer.")
    default_list_price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    default_cost_price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    is_published = models.BooleanField(
        default=False, help_text="Visible on the online storefront. Needs at least one image."
    )

    class Meta:
        constraints = [models.UniqueConstraint(fields=["supplier", "product_code"], name="uniq_supplier_product_code")]

    def clean(self):
        if self.is_published and self.pk and not self.images.exists():
            raise ValidationError({"is_published": "Add at least one image before publishing online."})
        self._reject_locked_code_change()

    @property
    def marketing_remaining(self):
        from .campaigns import marketing_scope_spent
        return self.marketing_budget - self.marketing_spent - marketing_scope_spent(product=self)

    def codes_are_locked(self):
        return bool(self.pk) and self.variants.exists()

    def _reject_locked_code_change(self):
        if not self.codes_are_locked():
            return
        old_code, old_supplier = Product.objects.filter(pk=self.pk).values_list("product_code", "supplier_id").first()
        new_code = (self.product_code or "").strip().upper()
        if old_code != new_code:
            raise ValidationError({"product_code": "This product code is already used in a SKU and cannot change."})
        if old_supplier != self.supplier_id:
            raise ValidationError({"supplier": "This product already has a SKU, so its supplier cannot change."})

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        touches_code = update_fields is None or any(
            name in update_fields for name in ("product_code", "supplier", "supplier_id")
        )
        if touches_code:
            self._reject_locked_code_change()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.supplier.code}-{self.product_code} {self.name}"


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    color = models.ForeignKey(
        Color, null=True, blank=True, on_delete=models.PROTECT, related_name="product_images",
        help_text="Blank = common product image; set a color for color-specific images.",
    )
    image = models.ImageField(upload_to="products/%Y/%m", max_length=255)
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_primary = models.BooleanField(default=False)

    def save(self, *args, **kwargs):
        with transaction.atomic():
            others = ProductImage.objects.filter(product=self.product, color=self.color).exclude(pk=self.pk)
            if not self.is_primary and not others.exists():
                self.is_primary = True
            if self.is_primary:
                others.filter(is_primary=True).update(is_primary=False)
            super().save(*args, **kwargs)

    def __str__(self):
        return f"Image {self.pk} of {self.product}"
    class Meta:
        ordering = ["-is_primary", "sort_order", "id"]

    @classmethod
    def for_product_color(cls, product, color):
        """Return color-specific images when present, otherwise common images."""
        specific = cls.objects.filter(product=product, color=color)
        return specific if specific.exists() else cls.objects.filter(product=product, color__isnull=True)


class ProductVariant(ActiveModel):
    """One size and color combination. Stock, price and SKU live here."""

    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="variants")
    size = models.ForeignKey(Size, on_delete=models.PROTECT, related_name="+")
    color = models.ForeignKey(Color, on_delete=models.PROTECT, related_name="+")
    sku = models.CharField(max_length=100, unique=True, editable=False)
    sku_overridden = models.BooleanField(
        default=False,
        help_text="Legacy flag for a SKU typed by hand before codes were locked. New SKUs leave this off.",
    )
    barcode = models.CharField(max_length=64, unique=True, null=True, blank=True)
    list_price = models.DecimalField("list price (excl. VAT)", **PRICE)
    cost_price = models.DecimalField(**PRICE)
    weight_kg = models.DecimalField(max_digits=6, decimal_places=3, default=Decimal("0.500"),
                                    help_text="Used for Pathao delivery price.")
    reorder_level = models.PositiveIntegerField(default=0, help_text="Low-stock view uses this.")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["product", "size", "color"], name="uniq_product_size_color")]

    def build_sku(self):
        from .sku import build_sku
        return build_sku(self)

    def clean(self):
        errors = self._identity_errors()
        if errors:
            raise ValidationError(errors)

    def _identity_errors(self):
        if not self.pk:
            return {}
        old = (
            ProductVariant.objects.filter(pk=self.pk)
            .values("size_id", "color_id", "product_id")
            .first()
        )
        if not old:
            return {}
        errors = {}
        if self.size_id != old["size_id"]:
            errors["size"] = "Size cannot change once the SKU exists."
        if self.color_id != old["color_id"]:
            errors["color"] = "Colour cannot change once the SKU exists."
        if self.product_id != old["product_id"]:
            errors["product"] = "Product cannot change once the SKU exists."
        return errors

    def save(self, *args, **kwargs):
        errors = self._identity_errors()
        if errors:
            raise ValidationError(errors)
        if self._state.adding:
            self.sku = self.build_sku()
            self.sku_overridden = False
        else:
            stored = (
                ProductVariant.objects.filter(pk=self.pk)
                .values("sku", "sku_overridden")
                .first()
            )
            if stored:
                self.sku = stored["sku"]
                self.sku_overridden = stored["sku_overridden"]
        try:
            super().save(*args, **kwargs)
        except IntegrityError as exc:
            if "sku" in str(exc).lower():
                raise ValidationError({"sku": f"{self.sku} is already used."}) from exc
            raise

    def __str__(self):
        return self.sku


class PriceRule(ActiveModel):
    """Sale, clearance or pop-up event price, by dates, channel and location."""
    def __str__(self):
        return self.name
    class Label(models.TextChoices):
        SALE = "sale", "Sale"
        CLEARANCE = "clearance", "Clearance"
        EVENT = "event", "Pop-up event price"

    class Kind(models.TextChoices):
        FIXED_PRICE = "fixed", "Fixed price (excl. VAT)"
        PERCENT_OFF = "percent", "Percent off list price"

    name = models.CharField(max_length=120)
    label = models.CharField(max_length=20, choices=Label.choices)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    value = models.DecimalField(max_digits=12, decimal_places=2)
    channel = models.CharField(max_length=20, choices=Channel.choices, blank=True, help_text="Blank = all channels.")
    location = models.ForeignKey("inventory.Location", null=True, blank=True, on_delete=models.CASCADE,
                                 related_name="price_rules", help_text="Blank = all locations.")
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    variant = models.ForeignKey(ProductVariant, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    priority = models.PositiveSmallIntegerField(default=10, help_text="Higher wins. Ties go to the lower price.")

    def clean(self):
        targets = [self.product_id, self.variant_id, self.category_id]
        if sum(t is not None for t in targets) != 1:
            raise ValidationError("Pick exactly one of product, variant or category.")
        if self.ends_at and self.starts_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "End must be after start."})
        if self.kind == self.Kind.PERCENT_OFF and not (0 < self.value <= 100):
            raise ValidationError({"value": "Percent must be between 0 and 100."})

    def price_for(self, variant):
        if self.kind == self.Kind.FIXED_PRICE:
            return money(self.value)
        return money(variant.list_price * (Decimal("100") - self.value) / Decimal("100"))

    def __str__(self):
        return self.name


def resolve_price(variant, *, channel=None, location=None, at=None):
    at = at or timezone.now()
    rules = PriceRule.objects.filter(is_active=True, starts_at__lte=at, ends_at__gte=at).filter(
        Q(variant=variant) | Q(product=variant.product) | Q(category=variant.product.category)
    ).filter(Q(channel="") | Q(channel=channel)).filter(Q(location__isnull=True) | Q(location=location))
    best = None
    for rule in rules:
        candidate = (rule.priority, -rule.price_for(variant), rule)
        if best is None or candidate[:2] > best[:2]:
            best = candidate
    if best is None:
        return variant.list_price, None
    return -best[1], best[2]


class Coupon(ActiveModel):
    def __str__(self):
            return self.code
    class Kind(models.TextChoices):
        PERCENT = "percent", "Percent off"
        FIXED = "fixed", "Fixed amount off"

    code = UpperCodeField(unique=True)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    value = models.DecimalField(max_digits=12, decimal_places=2)
    min_order_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    usage_limit = models.PositiveIntegerField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+",
                                   limit_choices_to={"role": "owner"})

    def is_valid_now(self, subtotal=Decimal("0"), at=None):
        at = at or timezone.now()
        if not self.is_active or not (self.starts_at <= at <= self.ends_at):
            return False
        if subtotal < self.min_order_amount:
            return False
        if self.usage_limit is not None and self.redemptions.count() >= self.usage_limit:
            return False
        return True

    def __str__(self):
        return self.code

    

def set_marketing_budget(*, user, amount, product=None, location=None):
    if not getattr(user, "can_set_budgets", False):
        raise PermissionError("Only the Owner can change a marketing budget.")
    amount = money(amount)
    if amount < 0:
        raise ValidationError("Marketing budget cannot be negative.")
    if (product is None) == (location is None):
        raise ValidationError("Set the budget on a product or a pop-up event, not both.")
    if product is not None:
        product.marketing_budget = amount
        product.save(update_fields=["marketing_budget", "updated_at"])
        return product
    location.event_marketing_budget = amount
    location.save(update_fields=["event_marketing_budget", "updated_at"])
    return location


class CatalogImportBatch(models.Model):
    content = models.BinaryField()
    original_name = models.CharField(max_length=255)
    content_sha256 = models.CharField(max_length=64, db_index=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="catalog_import_batches")
    uploaded_at = models.DateTimeField(auto_now_add=True)
    applied_at = models.DateTimeField(null=True, blank=True)
    applied_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="applied_catalog_import_batches")
    report = models.JSONField(default=list, blank=True)
    is_applied = models.BooleanField(default=False)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return f"Catalog import {self.pk}"


from .campaigns import CampaignVariant, CampaignVariantAllocation, MarketingCampaign  # noqa: E402,F401


class MarketingSpend(models.Model):
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.PROTECT, related_name="marketing_spends")
    location = models.ForeignKey(
        "inventory.Location", null=True, blank=True, on_delete=models.PROTECT, related_name="marketing_spends",
        help_text="Pop-up event this spend belongs to. Not used together with product.",
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2, help_text="Positive = spend. Negative = Owner reversal.")
    note = models.CharField(max_length=255, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return f"{self.amount} on {self.product or self.location}"
    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["product"]), models.Index(fields=["location"])]

    def clean(self):
        if (self.product_id is None) == (self.location_id is None):
            raise ValidationError("Record the spend against a product or a pop-up event, not both.")
        if self.amount == 0:
            raise ValidationError({"amount": "Amount cannot be zero."})

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Marketing spend rows cannot be edited. Post a reversing entry.")
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Marketing spend rows cannot be deleted. Post a reversing entry.")


def record_marketing_spend(*, user, amount, product=None, location=None, note=""):
    if not getattr(user, "can_record_marketing_spend", False):
        raise PermissionError("You cannot record marketing spend.")
    amount = money(amount)
    if amount < 0 and not getattr(user, "is_owner", False):
        raise PermissionError("Only the Owner can reverse a marketing spend.")
    return MarketingSpend.objects.create(
        product=product, location=location, amount=amount, note=note, recorded_by=user,
    )


from .campaigns import CampaignVariant, CampaignVariantAllocation, MarketingCampaign  # noqa: E402,F401
