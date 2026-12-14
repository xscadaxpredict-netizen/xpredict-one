"""
PLACING PEOPLE AT A TERRITORY IS AN ADMIN PANEL ACT (T3, the owner
2026-12-14): Territory Management's People tab places somebody at a territory
in any app that runs there, so it needs a permission of its own in the Admin
panel -- not DMS's `dms.user.update`, which an Organisation admin who is not
the owner does not hold.

- A new special action `assign_people`, "Assign people".
- `admin.territory.assign_people` on Security & Controls -> Territory
  Management, held by the built-in Organisation admin role (which holds every
  `admin.*` permission -- `catalogue.py`); the owner by rule.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

CODE = "admin.territory.assign_people"
ORG_ADMIN = "admin.org_admin"


def forward(apps, schema_editor):
    Action = apps.get_model("permissions", "Action")
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    Role = apps.get_model("permissions", "Role")
    RolePermission = apps.get_model("permissions", "RolePermission")

    Action.objects.update_or_create(
        code="assign_people",
        defaults={"name": "Assign people", "kind": "special", "display_order": 31},
    )
    section = AppSection.objects.get(app_id="admin", code="territory")
    permission, _ = Permission.objects.update_or_create(
        code=CODE,
        defaults={
            "app_id": "admin",
            "module": "security_and_controls",
            "group": "Territory Management",
            "label": "Place people at a territory, in an app that runs there",
            "section": section,
            "action_id": "assign_people",
        },
    )
    org_admin = Role.objects.filter(code=ORG_ADMIN, organization_id__isnull=True).first()
    if org_admin is not None:
        RolePermission.objects.get_or_create(role=org_admin, permission=permission)


def backward(apps, schema_editor):
    Action = apps.get_model("permissions", "Action")
    Permission = apps.get_model("permissions", "Permission")
    RolePermission = apps.get_model("permissions", "RolePermission")

    RolePermission.objects.filter(permission__code=CODE).delete()
    Permission.objects.filter(code=CODE).delete()
    Action.objects.filter(code="assign_people").delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0045_admin_territory_management")]

    operations = [migrations.RunPython(forward, backward)]
