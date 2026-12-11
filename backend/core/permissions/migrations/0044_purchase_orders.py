"""
DMS -> PURCHASE JOINS THE SECTION TREE (the owner, 2026-12-11; who-sees-what
step 2, piece 2b-2a).

Purchase (Nishanth's, 2026-12-09) borrowed Sales Orders' permissions
(`dms.order.*`) and had no section, so it could not be shared on its own row
and its menu was gated on Sales Orders. Now:

- A module `purchase`, "Purchase", right after Sales (the sidebar's order);
  Services moves down one. One sub-module `purchase_order`, "Purchase Orders".
- `dms.purchase_order.view/create/update/delete/send/cancel`, held by NO role:
  the owner alone, by rule, until a custom role gives them (the owner: "later I
  will create custom roles"). `send` and `cancel` are existing actions.
- Vendors are NOT here: they are the Procurement app's (the owner, 2026-12-11)
  and keep their endpoints' current permissions.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

DMS = "dms"

# (code, label)
NEW = [
    ("dms.purchase_order.view", "See purchase orders and their history"),
    ("dms.purchase_order.create", "Make a purchase order"),
    ("dms.purchase_order.update", "Edit a draft purchase order"),
    ("dms.purchase_order.delete", "Delete a draft purchase order"),
    ("dms.purchase_order.send", "Send a purchase order to its vendor"),
    ("dms.purchase_order.cancel", "Cancel a purchase order"),
]

# Services moves down one to make room for Purchase after Sales.
MOVED = {"services": (4, 5)}


def add(apps, schema_editor):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")

    for code, (_before, after) in MOVED.items():
        AppSection.objects.filter(app_id=DMS, code=code).update(display_order=after)
    purchase, _ = AppSection.objects.update_or_create(
        app_id=DMS,
        code="purchase",
        defaults={
            "level": "module",
            "name": "Purchase",
            "parent": None,
            "display_order": 4,
            "icon": "store",
        },
    )
    orders, _ = AppSection.objects.update_or_create(
        app_id=DMS,
        code="purchase_order",
        defaults={
            "level": "sub_module",
            "name": "Purchase Orders",
            "parent": purchase,
            "display_order": 1,
        },
    )
    for code, label in NEW:
        Permission.objects.update_or_create(
            code=code,
            defaults={
                "app_id": DMS,
                "module": "purchase",
                "group": "Purchase Orders",
                "label": label,
                "section": orders,
                "action_id": code.split(".")[2],
            },
        )


def remove(apps, schema_editor):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    RolePermission = apps.get_model("permissions", "RolePermission")

    new = [code for code, _label in NEW]
    RolePermission.objects.filter(permission__code__in=new).delete()
    Permission.objects.filter(code__in=new).delete()
    AppSection.objects.filter(app_id=DMS, code="purchase_order").delete()
    AppSection.objects.filter(app_id=DMS, code="purchase").delete()
    for code, (before, _after) in MOVED.items():
        AppSection.objects.filter(app_id=DMS, code=code).update(display_order=before)


class Migration(migrations.Migration):
    dependencies = [("permissions", "0043_seed_accounts_inventory_procurement_apps")]

    operations = [migrations.RunPython(add, remove)]
