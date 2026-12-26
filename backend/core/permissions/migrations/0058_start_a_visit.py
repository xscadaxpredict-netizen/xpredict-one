"""
STARTING A VISIT HAS ITS OWN PERMISSION (the owner, 2026-12-26; Q167).

"Start visit" asked for `sms.service_appointment.update`, so a technician who
may start a visit could also move its date, change who goes, and rewrite it.
`sms.service_appointment.start` is a new SPECIAL action, `start`, beside Cancel;
Edit no longer starts anything.

NOBODY LOSES IT: every role that holds `sms.service_appointment.update` today
is given it -- SMS Owner and SMS Admin, which hold every SMS permission
(`0056`), and an organisation's own. Taking Edit away from a technician's role
is then theirs to do.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`. IDEMPOTENT.
"""

from __future__ import annotations

from django.db import migrations

START = "sms.service_appointment.start"
UPDATE = "sms.service_appointment.update"


def forward(apps, schema_editor):
    Action = apps.get_model("permissions", "Action")
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")
    RolePermission = apps.get_model("permissions", "RolePermission")

    # 23 was free: the role builder's column comes before Cancel (28).
    Action.objects.update_or_create(
        code="start", defaults={"name": "Start", "kind": "special", "display_order": 23}
    )
    start, _ = Permission.objects.update_or_create(
        code=START,
        defaults={
            "app_id": "sms",
            "module": "services",
            "group": "Service Appointments",
            "label": "Start a visit",
            "section": AppSection.objects.get(app_id="sms", code="service_appointment"),
            "action_id": "start",
        },
    )
    Permission.objects.filter(code=UPDATE).update(
        label="Edit a service appointment, or restore a cancelled one"
    )
    for held in RolePermission.objects.filter(permission__code=UPDATE):
        RolePermission.objects.get_or_create(role_id=held.role_id, permission=start)


def backward(apps, schema_editor):
    Permission = apps.get_model("permissions", "Permission")
    RolePermission = apps.get_model("permissions", "RolePermission")

    RolePermission.objects.filter(permission__code=START).delete()
    Permission.objects.filter(code=START).delete()
    Permission.objects.filter(code=UPDATE).update(
        label="Edit a service appointment and move it along"
    )
    apps.get_model("permissions", "Action").objects.filter(code="start").delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0057_sms_uses_territories")]

    operations = [migrations.RunPython(forward, backward)]
