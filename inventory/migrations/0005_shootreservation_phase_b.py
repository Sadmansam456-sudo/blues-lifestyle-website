import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0004_purchaseorderdeletionlog"),
        ("catalog", "0010_marketingcampaign_phase_b"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ShootReservation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=160)),
                ("scheduled_at", models.DateTimeField()),
                ("notes", models.TextField(blank=True)),
                ("status", models.CharField(choices=[("planned", "Planned"), ("active", "Active"), ("resolved", "Resolved"), ("cancelled", "Cancelled")], default="planned", max_length=12)),
                ("resolved_at", models.DateTimeField(blank=True, null=True)),
                ("created_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_shoot_reservations", to=settings.AUTH_USER_MODEL)),
            ],
            options={"abstract": False},
        ),
        migrations.CreateModel(
            name="ShootReservationItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("quantity_reserved", models.PositiveIntegerField()),
                ("quantity_returned", models.PositiveIntegerField(default=0)),
                ("quantity_written_off", models.PositiveIntegerField(default=0)),
                ("due_at", models.DateTimeField(blank=True, null=True)),
                ("returned_at", models.DateTimeField(blank=True, null=True)),
                ("write_off_reason", models.TextField(blank=True)),
                ("written_off_at", models.DateTimeField(blank=True, null=True)),
                ("reservation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="items", to="inventory.shootreservation")),
                ("returned_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="confirmed_shoot_returns", to=settings.AUTH_USER_MODEL)),
                ("source_location", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="shoot_reservation_items", to="inventory.location")),
                ("variant", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="shoot_reservations", to="catalog.productvariant")),
                ("written_off_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="shoot_stock_writeoffs", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.AddConstraint(
            model_name="shootreservationitem",
            constraint=models.UniqueConstraint(fields=("reservation", "variant", "source_location"), name="uniq_shoot_reservation_variant_location"),
        ),
    ]
