"""
TERRITORY MANAGEMENT MOVES TO THE ADMIN PANEL (T2b, the owner 2026-12-12/14):
one territory tree per organisation (T2a), managed at organisation level by
the owner AND Organisation admins, in a NEW Admin panel module.

- A module `security_and_controls`, "Security & Controls", LAST in the Admin
  panel's menu (after User Management), with one sub-module `territory`,
  "Territory Management" -- the same shape DMS settings has.
- `admin.territory.view/create/update/set_status/delete`, held by the built-in
  Organisation admin role (`admin.org_admin`, which holds every `admin.*`
  permission -- `catalogue.py`); the owner by rule.
- `dms.territory.*` GO (held by no role: the owner alone), and DMS's
  Security & Controls -> Territory Management sub-module with them. DMS keeps
  its Security & Controls module (the position chart is DMS's own).

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

ADMIN = "admin"
DMS = "dms"
ORG_ADMIN = "admin.org_admin"

# (action, label) -- the same five DMS had, the same wording for the one tree.
ACTIONS = [
    ("view", "See the organisation's territory tree"),
    ("create", "Add a territory"),
    ("update", "Edit a territory's details, or move it"),
    ("set_status", "Close a territory, or reopen it"),
    ("delete", "Delete a territory, moving its records and people"),
]
OLD_LABELS = {
    "view": "See DMS's territory tree",
    "create": "Add a territory to DMS's tree",
    "update": "Edit a territory's details",
    "set_status": "Close a territory, or reopen it",
    "delete": "Delete a territory, moving its records and people",
}


def forward(apps, schema_editor):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    Role = apps.get_model("permissions", "Role")
    RolePermission = apps.get_model("permissions", "RolePermission")

    module, _ = AppSection.objects.update_or_create(
        app_id=ADMIN,
        code="security_and_controls",
        defaults={
            "level": "module",
            "name": "Security & Controls",
            "parent": None,
            "display_order": 4,
            "icon": "",
        },
    )
    section, _ = AppSection.objects.update_or_create(
        app_id=ADMIN,
        code="territory",
        defaults={
            "level": "sub_module",
            "name": "Territory Management",
            "parent": module,
            "display_order": 1,
        },
    )
    org_admin = Role.objects.filter(code=ORG_ADMIN, organization_id__isnull=True).first()
    for action, label in ACTIONS:
        permission, _ = Permission.objects.update_or_create(
            code=f"admin.territory.{action}",
            defaults={
                "app_id": ADMIN,
                "module": "security_and_controls",
                "group": "Territory Management",
                "label": label,
                "section": section,
                "action_id": action,
            },
        )
        if org_admin is not None:
            RolePermission.objects.get_or_create(role=org_admin, permission=permission)

    old = [f"dms.territory.{action}" for action, _label in ACTIONS]
    RolePermission.objects.filter(permission__code__in=old).delete()
    Permission.objects.filter(code__in=old).delete()
    AppSection.objects.filter(app_id=DMS, code="territory", level="sub_module").delete()


def backward(apps, schema_editor):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    RolePermission = apps.get_model("permissions", "RolePermission")

    dms_module = AppSection.objects.get(app_id=DMS, code="security_and_controls")
    dms_section, _ = AppSection.objects.update_or_create(
        app_id=DMS,
        code="territory",
        defaults={
            "level": "sub_module",
            "name": "Territory Management",
            "parent": dms_module,
            "display_order": 1,
        },
    )
    for action, label in OLD_LABELS.items():
        Permission.objects.update_or_create(
            code=f"dms.territory.{action}",
            defaults={
                "app_id": DMS,
                "module": "territories",
                "group": "Territories",
                "label": label,
                "section": dms_section,
                "action_id": action,
            },
        )
    new = [f"admin.territory.{action}" for action, _label in ACTIONS]
    RolePermission.objects.filter(permission__code__in=new).delete()
    Permission.objects.filter(code__in=new).delete()
    AppSection.objects.filter(app_id=ADMIN, code="territory").delete()
    AppSection.objects.filter(app_id=ADMIN, code="security_and_controls").delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0044_purchase_orders")]

    operations = [migrations.RunPython(forward, backward)]
