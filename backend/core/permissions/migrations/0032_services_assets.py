"""
SERVICES -> ASSETS (the owner, 2026-12-01; Assets step 2).

- A new module `services`, "Services", in the sidebar after Sales, with one
  sub-module `asset`, "Assets". Its code is NOT the held Site Services' old
  word (`service`): that module stays as it is until its replacement is built.
- `dms.asset.view/create/update/delete`, held by NO role: the owner alone, by
  rule, at first (the owner's choice for step 2).

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

DMS = "dms"

# (code, label)
NEW = [
    ("dms.asset.view", "See assets"),
    ("dms.asset.create", "Add an asset"),
    ("dms.asset.update", "Edit an asset"),
    ("dms.asset.delete", "Delete an asset"),
]


def add(apps, schema_editor):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")

    services, _ = AppSection.objects.update_or_create(
        app_id=DMS,
        code="services",
        defaults={"level": "module", "name": "Services", "parent": None, "display_order": 4},
    )
    asset, _ = AppSection.objects.update_or_create(
        app_id=DMS,
        code="asset",
        defaults={"level": "sub_module", "name": "Assets", "parent": services, "display_order": 1},
    )
    for code, label in NEW:
        Permission.objects.update_or_create(
            code=code,
            defaults={
                "app_id": DMS,
                "module": "services",
                "group": "Assets",
                "label": label,
                "section": asset,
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
    AppSection.objects.filter(app_id=DMS, code="asset").delete()
    AppSection.objects.filter(app_id=DMS, code="services").delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0031_companies_and_contacts")]

    operations = [migrations.RunPython(add, remove)]
