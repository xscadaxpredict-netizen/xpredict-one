"""
DMS -> ITEMS (the owner, 2026-11-27): one master list of everything DMS sells,
grown from the Product Catalog (which used to borrow `dms.order.confirm`).

See the list, add an item, edit one, mark one inactive or active again. No
delete: an item used in quotes is made inactive instead.

GRANTED TO NO ROLE, like `dms.territory.*` and `dms.position.*`: the owner holds
them by rule, and DMS's roles are not re-mapped until the owner restructures DMS
(C73 hold). The quote form's item picker still reads the catalogue on
`dms.enquiry.view`, so quoting is unaffected.

Module `items`. No section or action: DMS is outside the section tree (C79).

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it.

Control plane: a plain `migrate`, no `migrate_all_tenants`.
"""

from __future__ import annotations

from django.db import migrations

PERMISSIONS = [
    ("dms.item.view", "items", "Items", "See the item list"),
    ("dms.item.create", "items", "Items", "Add an item"),
    ("dms.item.update", "items", "Items", "Edit an item"),
    ("dms.item.deactivate", "items", "Items", "Mark an item inactive, or active again"),
]


def add(apps, schema_editor):
    Permission = apps.get_model("permissions", "Permission")

    for code, module, group, label in PERMISSIONS:
        Permission.objects.update_or_create(
            code=code,
            defaults={"app_id": "dms", "module": module, "group": group, "label": label},
        )


def remove(apps, schema_editor):
    Permission = apps.get_model("permissions", "Permission")
    Permission.objects.filter(code__in=[code for code, *_ in PERMISSIONS]).delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0027_dms_position")]

    operations = [migrations.RunPython(add, remove)]
