from decimal import Decimal

from django.db import migrations, models
import django.db.models.deletion


def copy_variant_prices_to_product(apps, schema_editor):
    Product = apps.get_model("catalog", "Product")
    Variant = apps.get_model("catalog", "ProductVariant")
    alias = schema_editor.connection.alias
    for product in Product.objects.using(alias).all().iterator():
        variant = Variant.objects.using(alias).filter(product_id=product.pk).order_by("pk").first()
        if variant is None:
            continue
        product.default_list_price = variant.list_price
        product.default_cost_price = variant.cost_price
        product.save(using=alias, update_fields=["default_list_price", "default_cost_price"])
        Variant.objects.using(alias).filter(product_id=product.pk).update(
            list_price=variant.list_price, cost_price=variant.cost_price,
        )


class Migration(migrations.Migration):
    dependencies = [("catalog", "0007_product_packaging_cost")]

    operations = [
        migrations.AddField(
            model_name="product", name="default_list_price",
            field=models.DecimalField(decimal_places=2, default=Decimal("0"), max_digits=12),
        ),
        migrations.AddField(
            model_name="product", name="default_cost_price",
            field=models.DecimalField(decimal_places=2, default=Decimal("0"), max_digits=12),
        ),
        migrations.AddField(
            model_name="productimage", name="color",
            field=models.ForeignKey(blank=True, help_text="Blank = common product image; set a color for color-specific images.", null=True, on_delete=django.db.models.deletion.PROTECT, related_name="product_images", to="catalog.color"),
        ),
        migrations.RunPython(copy_variant_prices_to_product, migrations.RunPython.noop),
    ]
