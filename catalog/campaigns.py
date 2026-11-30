"""Owner-managed marketing campaigns and immutable variant-level cost allocations."""
from decimal import Decimal, ROUND_DOWN

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Sum
from django.utils import timezone

from .models import ProductVariant

ZERO = Decimal("0.00")
CENT = Decimal("0.01")


class MarketingCampaign(models.Model):
    class Platform(models.TextChoices):
        FACEBOOK = "facebook", "Facebook"
        INSTAGRAM = "instagram", "Instagram"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        ACTIVE = "active", "Active"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    platform = models.CharField(max_length=12, choices=Platform.choices)
    name = models.CharField(max_length=160)
    scheduled_at = models.DateTimeField(null=True, blank=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    planned_budget = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    currency = models.CharField(max_length=3, default="BDT")
    objective = models.CharField(max_length=160, blank=True)
    notes = models.TextField(blank=True)
    ad_spend = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    content_cost = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    shoot_cost = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    creator_agency_cost = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PLANNED)
    variants = models.ManyToManyField(ProductVariant, through="CampaignVariant", related_name="marketing_campaigns")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="created_marketing_campaigns")
    created_at = models.DateTimeField(auto_now_add=True)
    allocation_finalized_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-scheduled_at", "name"]

    @property
    def actual_total(self):
        return sum((self.ad_spend, self.content_cost, self.shoot_cost, self.creator_agency_cost), ZERO)

    def save(self, *args, **kwargs):
        if self.pk and self.allocation_finalized_at:
            old = type(self).objects.filter(pk=self.pk).values(
                "platform", "name", "scheduled_at", "starts_at", "ends_at", "planned_budget", "currency",
                "objective", "notes", "ad_spend", "content_cost", "shoot_cost", "creator_agency_cost", "status",
            ).first()
            if old:
                for field, value in old.items():
                    if getattr(self, field) != value:
                        raise ValidationError("Finalized campaign costs/details cannot be changed.")
        super().save(*args, **kwargs)

    def clean(self):
        for field in ("planned_budget", "ad_spend", "content_cost", "shoot_cost", "creator_agency_cost"):
            if getattr(self, field) < ZERO:
                raise ValidationError({field: "Costs and budgets cannot be negative."})
        if self.starts_at and self.ends_at and self.ends_at < self.starts_at:
            raise ValidationError({"ends_at": "Campaign end must not precede its start."})

    @transaction.atomic
    def finalize_allocations(self, *, user):
        if not (user.is_superuser or getattr(user, "is_owner", False)):
            raise PermissionError("Only an Owner can finalize marketing allocations.")
        if self.allocation_finalized_at:
            raise ValidationError("Allocations are already finalized and immutable.")
        variants = list(self.variants.order_by("pk").values_list("pk", "product_id"))
        if not variants:
            raise ValidationError("Select at least one variant before finalizing actual costs.")
        total = self.actual_total.quantize(CENT)
        base = (total / Decimal(len(variants))).quantize(CENT, rounding=ROUND_DOWN)
        remainder = total - base * len(variants)
        for index, (variant_id, product_id) in enumerate(variants):
            share = base + (CENT if Decimal(index) < remainder / CENT else ZERO)
            CampaignVariantAllocation.objects.create(
                campaign=self, variant_id=variant_id, amount=share,
                snapshot_product_id=product_id, finalized_by=user,
            )
        finalized_at = timezone.now()
        type(self).objects.filter(pk=self.pk).update(
            allocation_finalized_at=finalized_at, status=self.Status.COMPLETED,
        )
        self.allocation_finalized_at = finalized_at
        self.status = self.Status.COMPLETED
        return total

    def __str__(self):
        return self.name


class CampaignVariant(models.Model):
    campaign = models.ForeignKey(MarketingCampaign, on_delete=models.CASCADE)
    variant = models.ForeignKey(ProductVariant, on_delete=models.PROTECT)

    def save(self, *args, **kwargs):
        if self.campaign.allocation_finalized_at:
            raise ValidationError("Finalized campaign variant selections are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.campaign.allocation_finalized_at:
            raise ValidationError("Finalized campaign variant selections are immutable.")
        return super().delete(*args, **kwargs)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["campaign", "variant"], name="uniq_campaign_variant")]

    def __str__(self):
        return f"{self.campaign}: {self.variant}"


class CampaignVariantAllocation(models.Model):
    campaign = models.ForeignKey(MarketingCampaign, on_delete=models.PROTECT, related_name="allocations")
    variant = models.ForeignKey(ProductVariant, on_delete=models.PROTECT, related_name="campaign_allocations")
    snapshot_product = models.ForeignKey("catalog.Product", on_delete=models.PROTECT, related_name="campaign_cost_allocations")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    finalized_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="finalized_campaign_allocations")
    finalized_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["campaign", "variant"], name="uniq_campaign_variant_allocation")]
        ordering = ["campaign_id", "variant_id"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Finalized marketing allocations are immutable.")
        if self.amount < ZERO:
            raise ValidationError("Allocation cannot be negative.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Finalized marketing allocations cannot be deleted.")

    def __str__(self):
        return f"{self.campaign}: {self.variant} {self.amount}"


def marketing_scope_spent(*, product=None, category=None, size=None):
    qs = CampaignVariantAllocation.objects.all()
    if product is not None:
        qs = qs.filter(snapshot_product=product)
    if category is not None:
        qs = qs.filter(snapshot_product__category=category)
    if size is not None:
        qs = qs.filter(variant__size=size)
    return qs.aggregate(total=Sum("amount"))["total"] or ZERO


def marketing_budget_report():
    from .models import Category, Product, ProductSizeBudget
    products = [{"product": p, "budget": p.marketing_budget,
                 "spent": marketing_scope_spent(product=p), "remaining": p.marketing_remaining}
                for p in Product.objects.all().iterator(chunk_size=500)]
    categories = [{"category": c, "budget": c.marketing_budget,
                   "spent": marketing_scope_spent(category=c), "remaining": c.marketing_remaining}
                  for c in Category.objects.all().iterator(chunk_size=500)]
    sizes = [{"scope": b, "budget": b.amount, "spent": b.marketing_spent, "remaining": b.marketing_remaining}
             for b in ProductSizeBudget.objects.select_related("product", "size").iterator(chunk_size=500)]
    planned = list(MarketingCampaign.objects.filter(status=MarketingCampaign.Status.PLANNED).values(
        "id", "name", "scheduled_at", "planned_budget", "currency"))
    allocations = CampaignVariantAllocation.objects.select_related("campaign", "variant", "snapshot_product").all()
    return {"products": products, "categories": categories, "product_sizes": sizes,
            "planned_campaigns": planned, "allocations": allocations}
