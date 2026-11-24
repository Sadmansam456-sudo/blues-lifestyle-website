from decimal import Decimal

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0009_alter_productimage_color_catalogimportbatch"),
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="category", name="marketing_budget",
            field=models.DecimalField(decimal_places=2, default=Decimal("0"), max_digits=12),
        ),
        migrations.CreateModel(
            name="MarketingCampaign",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("platform", models.CharField(choices=[("facebook", "Facebook"), ("instagram", "Instagram"), ("other", "Other")], max_length=12)),
                ("name", models.CharField(max_length=160)),
                ("scheduled_at", models.DateTimeField(blank=True, null=True)),
                ("starts_at", models.DateTimeField(blank=True, null=True)),
                ("ends_at", models.DateTimeField(blank=True, null=True)),
                ("planned_budget", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("currency", models.CharField(default="BDT", max_length=3)),
                ("objective", models.CharField(blank=True, max_length=160)),
                ("notes", models.TextField(blank=True)),
                ("ad_spend", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("content_cost", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("shoot_cost", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("creator_agency_cost", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("status", models.CharField(choices=[("planned", "Planned"), ("active", "Active"), ("completed", "Completed"), ("cancelled", "Cancelled")], default="planned", max_length=12)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("allocation_finalized_at", models.DateTimeField(blank=True, null=True)),
                ("created_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_marketing_campaigns", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-scheduled_at", "name"]},
        ),
        migrations.CreateModel(
            name="CampaignVariant",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("campaign", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="catalog.marketingcampaign")),
                ("variant", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="catalog.productvariant")),
            ],
        ),
        migrations.CreateModel(
            name="CampaignVariantAllocation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("amount", models.DecimalField(decimal_places=2, max_digits=12)),
                ("finalized_at", models.DateTimeField(auto_now_add=True)),
                ("campaign", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="allocations", to="catalog.marketingcampaign")),
                ("finalized_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="finalized_campaign_allocations", to=settings.AUTH_USER_MODEL)),
                ("snapshot_product", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="campaign_cost_allocations", to="catalog.product")),
                ("variant", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="campaign_allocations", to="catalog.productvariant")),
            ],
            options={"ordering": ["campaign_id", "variant_id"]},
        ),
        migrations.AddField(
            model_name="marketingcampaign", name="variants",
            field=models.ManyToManyField(related_name="marketing_campaigns", through="catalog.CampaignVariant", to="catalog.productvariant"),
        ),
        migrations.AddConstraint(
            model_name="campaignvariant",
            constraint=models.UniqueConstraint(fields=("campaign", "variant"), name="uniq_campaign_variant"),
        ),
        migrations.AddConstraint(
            model_name="campaignvariantallocation",
            constraint=models.UniqueConstraint(fields=("campaign", "variant"), name="uniq_campaign_variant_allocation"),
        ),
        migrations.CreateModel(
            name="ProductSizeBudget",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("amount", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_product_size_budgets", to=settings.AUTH_USER_MODEL)),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="size_budgets", to="catalog.product")),
                ("size", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="product_budgets", to="catalog.size")),
            ],
        ),
        migrations.AddConstraint(
            model_name="productsizebudget",
            constraint=models.UniqueConstraint(fields=("product", "size"), name="uniq_product_size_budget"),
        ),
    ]
