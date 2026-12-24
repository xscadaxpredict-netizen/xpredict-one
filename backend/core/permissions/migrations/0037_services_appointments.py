"""
SERVICES -> SERVICE APPOINTMENTS (the owner, 2026-12-03; Service Appointments
step 2).

- A new sub-module `service_appointment`, "Service Appointments", FOURTH under
  Services: Assets, Requests, Work Orders, then the visits made for them.
- `dms.service_appointment.view/create/update/delete/cancel`, held by NO role: the
  owner alone, by rule, at first. Moving an appointment along (start,
  complete, take back) is `update`; cancelling is `cancel`; delete is a
  Scheduled one only. The `cancel` action exists since `0033`.
- NOT `dms.appointment.*`: those are the OLD Site Services visits' codes,
  held by built-in roles (Fleet viewer and more); reusing them would hand
  those roles the new screens.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

DMS = "dms"

# (code, label)
NEW = [
    ("dms.service_appointment.view", "See service appointments"),
    ("dms.service_appointment.create", "Make a service appointment"),
    ("dms.service_appointment.update", "Edit a service appointment and move it along"),
    ("dms.service_appointment.delete", "Delete a scheduled service appointment"),
    ("dms.service_appointment.cancel", "Cancel a service appointment"),
]


def add(apps, schema_editor):
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")

    services = AppSection.objects.get(app_id=DMS, code="services")
    appointment, _ = AppSection.objects.update_or_create(
        app_id=DMS,
        code="service_appointment",
        defaults={
            "level": "sub_module",
            "name": "Service Appointments",
            "parent": services,
            "display_order": 4,
        },
    )
    for code, label in NEW:
        Permission.objects.update_or_create(
            code=code,
            defaults={
                "app_id": DMS,
                "module": "services",
                "group": "Service Appointments",
                "label": label,
                "section": appointment,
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
    AppSection.objects.filter(app_id=DMS, code="service_appointment").delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0036_services_order")]

    operations = [migrations.RunPython(add, remove)]
