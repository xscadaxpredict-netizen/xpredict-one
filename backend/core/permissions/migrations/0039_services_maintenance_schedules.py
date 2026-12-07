"""
SERVICES -> SCHEDULED MAINTENANCE (the owner, 2026-12-07; the AMC split, step C).

- A new sub-module `maintenance_schedule`, "Scheduled Maintenance", SIXTH under
  Services: after AMC Plans, the contracts whose assets it services.
- `dms.maintenance_schedule.view/create/update/delete/cancel`, held by NO role:
  the owner alone, by rule, at first. Editing and taking a cancelled schedule
  back are `update`; cancelling is `cancel`; delete is a schedule that has made
  no work order.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

DMS = "dms"

# (code, label)
NEW = [
    ("dms.maintenance_schedule.view", "See scheduled maintenance"),
    ("dms.maintenance_schedule.create", "Make a scheduled maintenance"),
    (
        "dms.maintenance_schedule.update",
        "Edit a scheduled maintenance and take a cancelled one back",
    ),
    (
        "dms.maintenance_schedule.delete",
        "Delete a scheduled maintenance that has made no work order",
    ),
    ("dms.maintenance_schedule.cancel", "Cancel a scheduled maintenance"),
]


def add(apps, schema_editor):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")

    services = AppSection.objects.get(app_id=DMS, code="services")
    schedule, _ = AppSection.objects.update_or_create(
        app_id=DMS,
        code="maintenance_schedule",
        defaults={
            "level": "sub_module",
            "name": "Scheduled Maintenance",
            "parent": services,
            "display_order": 6,
        },
    )
    for code, label in NEW:
        Permission.objects.update_or_create(
            code=code,
            defaults={
                "app_id": DMS,
                "module": "services",
                "group": "Scheduled Maintenance",
                "label": label,
                "section": schedule,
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
    AppSection.objects.filter(app_id=DMS, code="maintenance_schedule").delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0038_services_amc_plans")]

    operations = [migrations.RunPython(add, remove)]
