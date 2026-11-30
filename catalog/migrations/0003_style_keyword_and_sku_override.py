from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0002_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="style_keyword",
            field=models.CharField(
                blank=True,
                help_text="One word, such as Slim or Polo. The first 3 letters go into the SKU. If blank, the first word of the description is used.",
                max_length=40,
            ),
        ),
        migrations.AddField(
            model_name="productvariant",
            name="sku_overridden",
            field=models.BooleanField(
                default=False,
                help_text="Set when the owner replaced an auto SKU that clashed with another variant.",
            ),
        ),
        migrations.AlterField(
            model_name="productvariant",
            name="sku",
            field=models.CharField(max_length=100, unique=True),
        ),
    ]
