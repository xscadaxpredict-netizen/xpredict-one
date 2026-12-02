"""
SERVICES -> WORK ORDERS (the owner, 2026-12-02; Work Orders step 2).

- A new sub-module `work_order`, "Work Orders", SECOND under Services (Zoho's
  order: requests, then the jobs made from them); Assets moves to third.
- `dms.work_order.view/create/update/delete/cancel`, held by NO role: the
  owner alone, by rule, at first. Converting a request is `create` (with
  `dms.request.view`); moving a work order along (In Progress, Completed,
  taking it back) is `update`; cancelling is `cancel`; delete is a New one only.
  The `cancel` action exists since `0033`.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

DMS = "dms"

# (code, label)
NEW = [
    ("dms.work_order.view", "See work orders"),
    ("dms.work_order.create", "Create a work order, or convert a request"),
    ("dms.work_order.update", "Edit a work order and move it along"),
    ("dms.work_order.delete", "Delete a new work order"),
    ("dms.work_order.cancel", "Cancel a work order"),
]


def add(apps, schema_editor):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")

    services = AppSection.objects.get(app_id=DMS, code="services")
    work_order, _ = AppSection.objects.update_or_create(
        app_id=DMS,
        code="work_order",
        defaults={
            "level": "sub_module",
            "name": "Work Orders",
            "parent": services,
            "display_order": 2,
        },
    )
    AppSection.objects.filter(app_id=DMS, code="asset").update(display_order=3)

    for code, label in NEW:
        Permission.objects.update_or_create(
            code=code,
            defaults={
                "app_id": DMS,
                "module": "services",
                "group": "Work Orders",
                "label": label,
                "section": work_order,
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
    AppSection.objects.filter(app_id=DMS, code="work_order").delete()
    AppSection.objects.filter(app_id=DMS, code="asset").update(display_order=2)


class Migration(migrations.Migration):
    dependencies = [("permissions", "0034_customers_absorb_contacts")]

    operations = [migrations.RunPython(add, remove)]
