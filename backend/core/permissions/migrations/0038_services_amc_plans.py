"""
SERVICES -> AMC PLANS (the owner, 2026-12-04; AMC plans step 2).

- A new sub-module `amc_plan`, "AMC Plans", FIFTH under Services: Assets,
  Requests, Work Orders, Service Appointments, then the maintenance contracts
  that will make work orders.
- `dms.amc_plan.view/create/update/delete/cancel`, held by NO role: the owner
  alone, by rule, at first. Editing and taking a cancelled plan back are
  `update`; cancelling is `cancel`; delete is a plan with no visit done.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

DMS = "dms"

# (code, label)
NEW = [
    ("dms.amc_plan.view", "See AMC plans"),
    ("dms.amc_plan.create", "Make an AMC plan"),
    ("dms.amc_plan.update", "Edit an AMC plan and take a cancelled one back"),
    ("dms.amc_plan.delete", "Delete an AMC plan with no visit done"),
    ("dms.amc_plan.cancel", "Cancel an AMC plan"),
]


def add(apps, schema_editor):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")

    services = AppSection.objects.get(app_id=DMS, code="services")
    plan, _ = AppSection.objects.update_or_create(
        app_id=DMS,
        code="amc_plan",
        defaults={
            "level": "sub_module",
            "name": "AMC Plans",
            "parent": services,
            "display_order": 5,
        },
    )
    for code, label in NEW:
        Permission.objects.update_or_create(
            code=code,
            defaults={
                "app_id": DMS,
                "module": "services",
                "group": "AMC Plans",
                "label": label,
                "section": plan,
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
    AppSection.objects.filter(app_id=DMS, code="amc_plan").delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0037_services_appointments")]

    operations = [migrations.RunPython(add, remove)]
