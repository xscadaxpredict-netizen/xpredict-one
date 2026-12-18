"""
THE POSITION CHART MOVES TO THE ADMIN PANEL (the owner, 2026-12-17): one chart
per organisation (`organizations/0041`), every app's people placed on it,
managed at the organisation only.

- A sub-module `position`, "Position", in the Admin panel's Security &
  Controls (after Territory Management).
- `admin.position.view/create/update/delete`, ORGANISATION-ONLY (the flag
  `0047` added): a role holding them is never given to somebody placed at a
  territory. Held by the built-in Organisation admin role (`admin.org_admin`,
  which holds every `admin.*` permission); the owner by rule.
- `dms.position.*` GO, and `dms.sharing.*` with them (data sharing was retired
  in T1; Q138): taken out of every role holding them -- built-in roles held
  none; an organisation's own DMS roles may have. DMS's Security & Controls ->
  Position and Sharing (its Position and Sharing tabs) goes, and DMS's
  Security & Controls module with it, which then holds nothing.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

ADMIN = "admin"
DMS = "dms"
ORG_ADMIN = "admin.org_admin"

ACTIONS = [
    ("view", "See the organisation's position chart"),
    ("create", "Add a position"),
    ("update", "Edit a position, or change whom it reports to"),
    ("delete", "Delete a position"),
]

# What `0027` / `0029` made, for the reverse.
OLD_POSITION = [
    ("view", "See DMS's position chart"),
    ("create", "Add a position to DMS's chart"),
    ("update", "Edit or move a position"),
    ("delete", "Delete a position"),
]
OLD_SHARING = [
    ("view", "See how records are shared"),
    ("update", "Change how records are shared"),
]


def forward(apps, schema_editor):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    Role = apps.get_model("permissions", "Role")
    RolePermission = apps.get_model("permissions", "RolePermission")

    module = AppSection.objects.get(app_id=ADMIN, code="security_and_controls")
    section, _ = AppSection.objects.update_or_create(
        app_id=ADMIN,
        code="position",
        defaults={
            "level": "sub_module",
            "name": "Position",
            "parent": module,
            "display_order": 2,
        },
    )
    org_admin = Role.objects.filter(code=ORG_ADMIN, organization_id__isnull=True).first()
    for action, label in ACTIONS:
        permission, _ = Permission.objects.update_or_create(
            code=f"admin.position.{action}",
            defaults={
                "app_id": ADMIN,
                "module": "security_and_controls",
                "group": "Position",
                "label": label,
                "section": section,
                "action_id": action,
                "organisation_only": True,
            },
        )
        if org_admin is not None:
            RolePermission.objects.get_or_create(role=org_admin, permission=permission)

    old = [f"dms.position.{action}" for action, _label in OLD_POSITION] + [
        f"dms.sharing.{action}" for action, _label in OLD_SHARING
    ]
    RolePermission.objects.filter(permission__code__in=old).delete()
    Permission.objects.filter(code__in=old).delete()
    AppSection.objects.filter(app_id=DMS, code__in=["position", "sharing"], level="tab").delete()
    AppSection.objects.filter(app_id=DMS, code="position_and_sharing").delete()
    dms_module = AppSection.objects.filter(app_id=DMS, code="security_and_controls").first()
    if dms_module is not None and not AppSection.objects.filter(parent=dms_module).exists():
        dms_module.delete()


def backward(apps, schema_editor):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    RolePermission = apps.get_model("permissions", "RolePermission")

    # As `0029` drew them: DMS's module 11th, the sub-module second in it.
    dms_module, _ = AppSection.objects.update_or_create(
        app_id=DMS,
        code="security_and_controls",
        defaults={"level": "module", "name": "Security & Controls", "parent": None, "display_order": 11},
    )
    sub, _ = AppSection.objects.update_or_create(
        app_id=DMS,
        code="position_and_sharing",
        defaults={
            "level": "sub_module",
            "name": "Position and Sharing",
            "parent": dms_module,
            "display_order": 2,
        },
    )
    tabs = {}
    for order, (code, name) in enumerate([("position", "Position"), ("sharing", "Sharing")], 1):
        tabs[code], _ = AppSection.objects.update_or_create(
            app_id=DMS,
            code=code,
            defaults={"level": "tab", "name": name, "parent": sub, "display_order": order},
        )
    for code, group, rows in (
        ("position", "Positions", OLD_POSITION),
        ("sharing", "Sharing", OLD_SHARING),
    ):
        for action, label in rows:
            Permission.objects.update_or_create(
                code=f"dms.{code}.{action}",
                defaults={
                    "app_id": DMS,
                    "module": "positions",
                    "group": group,
                    "label": label,
                    "section": tabs[code],
                    "action_id": action,
                },
            )
    new = [f"admin.position.{action}" for action, _label in ACTIONS]
    RolePermission.objects.filter(permission__code__in=new).delete()
    Permission.objects.filter(code__in=new).delete()
    AppSection.objects.filter(app_id=ADMIN, code="position").delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0047_organisation_only_permissions")]

    operations = [migrations.RunPython(forward, backward)]
