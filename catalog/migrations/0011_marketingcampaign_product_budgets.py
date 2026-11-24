from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("catalog", "0010_marketingcampaign_phase_b")]

    operations = [
        migrations.AddField(
            model_name="marketingcampaign",
            name="product_budgets",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
