"""Roles: which group each role gets and what each group may do.

Edit ROLE_PERMISSIONS to change access, then run:  python manage.py setup_roles
Format:  "app.model": "actions"   (actions: view add change delete)
"*" means every project model. Nobody gets delete on money or stock records;
records are deactivated, not deleted. Stock and invoices change only through code.
"""
from django.contrib.auth.models import Group

GROUP_NAMES = {
    "owner": "Owner",
    "store_staff": "Store Staff",
    "warehouse_staff": "Warehouse Staff",
}

CATALOG_VIEW = {f"catalog.{m}": "view" for m in
                ("supplier", "category", "size", "color", "product", "productimage", "productvariant")}

ROLE_PERMISSIONS = {
    "Owner": {
        "*": "view",
        "accounts.user": "add change",
        "core.businesssettings": "change",
        "core.ownernotification": "change",
        "catalog.supplier": "add change",
        "catalog.category": "add change",
        "catalog.size": "add change",
        "catalog.color": "add change",
        "catalog.product": "add change",
        "catalog.catalogimportbatch": "view add change",
        "catalog.productimage": "add change delete",
        "catalog.productvariant": "add change",
        "catalog.pricerule": "add change",
        "catalog.coupon": "add change",
        "catalog.marketingspend": "add",
        "catalog.marketingcampaign": "view add change",
        "catalog.campaignvariant": "view add change delete",
        "catalog.campaignvariantallocation": "view",
        "catalog.productsizebudget": "view add change",
        "inventory.location": "add change",
        "inventory.stocktransfer": "add change",
        "inventory.stocktransferitem": "add change delete",
        "inventory.purchaseorder": "add change",
        "inventory.purchaseorderitem": "add change delete",
        "inventory.purchaseorderdeletionlog": "view",
        "inventory.shootreservation": "view add change",
        "inventory.shootreservationitem": "view add change",
        "sales.order": "change",
        "sales.payment": "change",
        "sales.delivery": "change",
        "sales.salesreturn": "add change",
        "sales.returnitem": "add change",
        "sales.invoice": "change",
        "crm.customer": "add change",
        "crm.customeraddress": "add change delete",
    },
    "Store Staff": {
        **CATALOG_VIEW,
        "catalog.pricerule": "view",
        "catalog.marketingspend": "view add",
        "inventory.location": "view",
        "inventory.stocklevel": "view",
        "sales.order": "view",
        "sales.orderitem": "view",
        "sales.payment": "view add change",
        "sales.paymenteditlog": "view",
        "sales.delivery": "view change",
        "sales.salesreturn": "view add",
        "sales.returnitem": "view add",
        "sales.invoice": "view",
        "sales.pathaocity": "view",
        "sales.pathaozone": "view",
        "sales.pathaoarea": "view",
        "crm.customer": "view add change",
        "crm.customeraddress": "view add change delete",
    },
    "Warehouse Staff": {
        **CATALOG_VIEW,
        "inventory.location": "view",
        "inventory.stocklevel": "view",
        "inventory.stockmovement": "view",
        "inventory.stocktransfer": "view add change",
        "inventory.stocktransferitem": "view add change delete",
        "inventory.purchaseorder": "view add change",
        "inventory.purchaseorderitem": "view add change delete",
        "sales.order": "view",
        "sales.orderitem": "view",
        "sales.delivery": "view",
    },
}


def sync_user(user):
    """Put the user in the group for their role and let them into the admin.

    A superuser counts as the Owner. Uses update() so it never re-triggers post_save.
    """
    changes = {}
    role = user.role
    if user.is_superuser and role != "owner":
        role = changes["role"] = "owner"
    if not user.is_staff:
        changes["is_staff"] = True
    if changes:
        type(user).objects.filter(pk=user.pk).update(**changes)
        for field, value in changes.items():
            setattr(user, field, value)
    group = Group.objects.filter(name=GROUP_NAMES.get(role, "")).first()
    if group:
        user.groups.set([group])
