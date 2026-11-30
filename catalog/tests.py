from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from catalog.campaigns import CampaignVariant, CampaignVariantAllocation, MarketingCampaign
from catalog.models import Category, Color, Product, ProductVariant, Size, Supplier
from inventory.models import Location, ShootReservation, StockLevel, StockMovement
from inventory.shoots import available_quantity, confirm_shoot_return, reserve_for_shoot, write_off_shoot_quantity


class PhaseBMarketingTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="phaseb-owner", role="owner")
        supplier = Supplier.objects.create(code="TST", name="Test")
        category = Category.objects.create(name="Phase B Test")
        self.size = Size.objects.create(code="M", label="Medium")
        color = Color.objects.create(code="RED", label="Red")
        self.product = Product.objects.create(
            supplier=supplier, product_code="TEE", name="Test Tee", category=category,
            marketing_budget=Decimal("100"), default_list_price=Decimal("50"), default_cost_price=Decimal("20"),
        )
        self.variant = ProductVariant.objects.create(
            product=self.product, size=self.size, color=color,
            list_price=Decimal("50"), cost_price=Decimal("20"),
        )

    def test_final_campaign_cost_is_split_and_immutable(self):
        other_size = Size.objects.create(code="L", label="Large")
        other_variant = ProductVariant.objects.create(
            product=self.product, size=other_size, color=self.variant.color,
            list_price=Decimal("50"), cost_price=Decimal("20"),
        )
        campaign = MarketingCampaign.objects.create(
            platform=MarketingCampaign.Platform.INSTAGRAM, name="Spring campaign",
            ad_spend=Decimal("10.01"), created_by=self.owner,
        )
        CampaignVariant.objects.create(campaign=campaign, variant=self.variant)
        CampaignVariant.objects.create(campaign=campaign, variant=other_variant)
        campaign.finalize_allocations(user=self.owner)
        allocations = list(campaign.allocations.order_by("variant_id").values_list("amount", flat=True))
        self.assertEqual(allocations, [Decimal("5.01"), Decimal("5.00")])
        self.assertEqual(sum(allocations), Decimal("10.01"))
        campaign.refresh_from_db()
        campaign.ad_spend = Decimal("20")
        with self.assertRaises(ValidationError):
            campaign.save()
        row = campaign.allocations.first()
        row.amount = Decimal("1")
        with self.assertRaises(ValidationError):
            row.save()


class PhaseBShootReservationTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="shoot-owner", role="owner")
        supplier = Supplier.objects.create(code="SHO", name="Shoot")
        category = Category.objects.create(name="Shoot Test")
        size = Size.objects.create(code="M", label="Medium")
        color = Color.objects.create(code="BLU", label="Blue")
        product = Product.objects.create(supplier=supplier, product_code="TOP", name="Top", category=category)
        self.variant = ProductVariant.objects.create(product=product, size=size, color=color,
                                                     list_price=Decimal("50"), cost_price=Decimal("20"))
        self.location = Location.objects.create(name="Shoot stock", code="SHOOT-TEST", location_type=Location.Type.WAREHOUSE)
        StockLevel.objects.create(variant=self.variant, location=self.location, quantity=5)
        StockMovement.objects.create(variant=self.variant, location=self.location, quantity=5,
                                     movement_type=StockMovement.Type.OPENING, unit_cost=Decimal("20"))
        self.reservation = ShootReservation.objects.create(name="Lookbook", scheduled_at=timezone.now(), created_by=self.owner)

    def test_reservation_blocks_stock_out_and_return_releases_availability(self):
        item = reserve_for_shoot(reservation=self.reservation, variant=self.variant, location=self.location, quantity=3)
        self.assertEqual(available_quantity(variant=self.variant, location=self.location), 2)
        before = StockMovement.objects.count()
        confirm_shoot_return(item=item, quantity=2, user=self.owner)
        self.assertEqual(StockMovement.objects.count(), before)
        self.assertEqual(available_quantity(variant=self.variant, location=self.location), 4)

    def test_reasoned_writeoff_posts_adjustment(self):
        item = reserve_for_shoot(reservation=self.reservation, variant=self.variant, location=self.location, quantity=2)
        with self.assertRaises(ValidationError):
            write_off_shoot_quantity(item=item, quantity=1, reason="", user=self.owner)
        write_off_shoot_quantity(item=item, quantity=1, reason="Used for photography", user=self.owner)
        self.assertEqual(StockLevel.objects.get(variant=self.variant, location=self.location).quantity, 4)
        movement = StockMovement.objects.filter(movement_type=StockMovement.Type.ADJUSTMENT).latest("created_at")
        self.assertIn("Used for photography", movement.note)
