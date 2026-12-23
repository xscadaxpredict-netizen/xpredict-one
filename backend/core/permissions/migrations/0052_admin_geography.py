"""
THE GEOGRAPHY TREE (the owner, 2026-12-22): the organisation's map, to which
every territory is assigned. Managed in the Admin panel -> Security & Controls
-> Geography, after Territory Management and Position.

- A sub-module `geography`, "Geography".
- A new special action `assign_territories`, "Assign territories".
- `admin.geography.view/create/update/delete/assign_territories`,
  ORGANISATION-ONLY (the flag `0047` added): the map is drawn at the
  organisation, never by a territory. Held by the built-in Organisation admin
  role (`admin.org_admin`, which holds every `admin.*` permission); the owner
  by rule.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

ADMIN = "admin"
ORG_ADMIN = "admin.org_admin"

ACTIONS = [
    ("view", "See the organisation's geography tree"),
    ("create", "Add a location"),
    ("update", "Rename a location, or move it under another"),
    ("delete", "Delete a location"),
    ("assign_territories", "Assign territories to a location"),
]


def forward(apps, schema_editor):
    Action = apps.get_model("permissions", "Action")
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    Role = apps.get_model("permissions", "Role")
    RolePermission = apps.get_model("permissions", "RolePermission")

    Action.objects.update_or_create(
        code="assign_territories",
        defaults={"name": "Assign territories", "kind": "special", "display_order": 32},
    )
    module = AppSection.objects.get(app_id=ADMIN, code="security_and_controls")
    section, _ = AppSection.objects.update_or_create(
        app_id=ADMIN,
        code="geography",
        defaults={
            "level": "sub_module",
            "name": "Geography",
            "parent": module,
            "display_order": 3,
        },
    )
    org_admin = Role.objects.filter(code=ORG_ADMIN, organization_id__isnull=True).first()
    for action, label in ACTIONS:
        permission, _ = Permission.objects.update_or_create(
            code=f"admin.geography.{action}",
            defaults={
                "app_id": ADMIN,
                "module": "security_and_controls",
                "group": "Geography",
                "label": label,
                "section": section,
                "action_id": action,
                "organisation_only": True,
            },
        )
        if org_admin is not None:
            RolePermission.objects.get_or_create(role=org_admin, permission=permission)


def backward(apps, schema_editor):
    Action = apps.get_model("permissions", "Action")
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    RolePermission = apps.get_model("permissions", "RolePermission")

    codes = [f"admin.geography.{action}" for action, _label in ACTIONS]
    RolePermission.objects.filter(permission__code__in=codes).delete()
    Permission.objects.filter(code__in=codes).delete()
    AppSection.objects.filter(app_id=ADMIN, code="geography").delete()
    Action.objects.filter(code="assign_territories").delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0051_role_territory")]

    operations = [migrations.RunPython(forward, backward)]
