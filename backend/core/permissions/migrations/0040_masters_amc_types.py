"""
DMS SETTINGS -> MASTERS -> AMC TYPES (the owner, 2026-12-07): the organisation's
own AMC types, with their clauses and documents.

- A new sub-module `amc_type`, "AMC Types", SECOND under Masters (after Bank
  Accounts).
- `dms.amc_type.view/create/update/delete`, held by NO role: the owner alone,
  by rule, at first -- like the rest of the gear. Making a type active or
  inactive, its clauses and its documents are `update`; delete is a type no
  plan is on. The AMC plan form reads the active types on `dms.amc_plan.view`.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

DMS = "dms"

# (code, label)
NEW = [
    ("dms.amc_type.view", "See the AMC types"),
    ("dms.amc_type.create", "Make an AMC type"),
    ("dms.amc_type.update", "Edit an AMC type, its clauses and documents"),
    ("dms.amc_type.delete", "Delete an AMC type no plan is on"),
]


def add(apps, schema_editor):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")

    masters = AppSection.objects.get(app_id=DMS, code="masters")
    amc_type, _ = AppSection.objects.update_or_create(
        app_id=DMS,
        code="amc_type",
        defaults={
            "level": "sub_module",
            "name": "AMC Types",
            "parent": masters,
            "display_order": 2,
        },
    )
    for code, label in NEW:
        Permission.objects.update_or_create(
            code=code,
            defaults={
                "app_id": DMS,
                "module": "masters",
                "group": "AMC Types",
                "label": label,
                "section": amc_type,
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
    AppSection.objects.filter(app_id=DMS, code="amc_type").delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0039_services_maintenance_schedules")]

    operations = [migrations.RunPython(add, remove)]
