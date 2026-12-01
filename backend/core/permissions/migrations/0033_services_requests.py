"""
SERVICES -> REQUESTS (the owner, 2026-12-01; Requests step 2).

- A new sub-module `request`, "Requests", FIRST under Services (Zoho's order:
  requests are the day's work); Assets moves to second.
- A new special action `cancel`, "Cancel".
- `dms.request.view/create/update/delete/cancel`, held by NO role: the owner
  alone, by rule, at first. Moving a request along (In Progress, Completed,
  taking it back) is `update`; cancelling is `cancel`; delete is a New request only.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

DMS = "dms"

# (code, name, display_order) -- special. After `void` (27).
SPECIAL_ACTIONS = [("cancel", "Cancel", 28)]

# (code, label)
NEW = [
    ("dms.request.view", "See service requests"),
    ("dms.request.create", "Raise a service request"),
    ("dms.request.update", "Edit a service request and move it along"),
    ("dms.request.delete", "Delete a new service request"),
    ("dms.request.cancel", "Cancel a service request"),
]


def add(apps, schema_editor):
    Action = apps.get_model("permissions", "Action")
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")

    for code, name, order in SPECIAL_ACTIONS:
        Action.objects.update_or_create(
            code=code, defaults={"name": name, "kind": "special", "display_order": order}
        )

    services = AppSection.objects.get(app_id=DMS, code="services")
    request, _ = AppSection.objects.update_or_create(
        app_id=DMS,
        code="request",
        defaults={"level": "sub_module", "name": "Requests", "parent": services, "display_order": 1},
    )
    AppSection.objects.filter(app_id=DMS, code="asset").update(display_order=2)

    for code, label in NEW:
        Permission.objects.update_or_create(
            code=code,
            defaults={
                "app_id": DMS,
                "module": "services",
                "group": "Requests",
                "label": label,
                "section": request,
                "action_id": code.split(".")[2],
            },
        )


def remove(apps, schema_editor):
    Action = apps.get_model("permissions", "Action")
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    RolePermission = apps.get_model("permissions", "RolePermission")

    new = [code for code, _label in NEW]
    RolePermission.objects.filter(permission__code__in=new).delete()
    Permission.objects.filter(code__in=new).delete()
    AppSection.objects.filter(app_id=DMS, code="request").delete()
    AppSection.objects.filter(app_id=DMS, code="asset").update(display_order=1)
    Action.objects.filter(code__in=[code for code, *_rest in SPECIAL_ACTIONS]).delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0032_services_assets")]

    operations = [migrations.RunPython(add, remove)]
