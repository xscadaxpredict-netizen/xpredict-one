"""
SERVICES -> SERVICE REPORTS (the owner, 2026-12-08; after Zoho FSM, step 2).

- A new sub-module `service_report`, "Service Reports", FIFTH under Services:
  right after Service Appointments, whose visits they record. AMC Plans and
  Scheduled Maintenance move down one (sixth and seventh).
- Two new SPECIAL actions: `sign` (the technician's and the customer's
  signatures, on the device, and sending a sign link) and `reopen` (a signed
  report back to a draft, with a reason).
- `dms.service_report.view/create/update/sign/reopen`, held by NO role: the
  owner alone, by rule, at first. There is no delete -- a report is the record
  of a visit. The old Site Services reports keep `dms.jobcard.*`, untouched.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors it. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

DMS = "dms"

# (code, name, display_order) -- special. After `cancel` (28).
SPECIAL_ACTIONS = [
    ("sign", "Sign", 29),
    ("reopen", "Reopen", 30),
]

# (code, label)
NEW = [
    ("dms.service_report.view", "See service reports and their photos and signatures"),
    ("dms.service_report.create", "Write a service report for a visit in progress"),
    ("dms.service_report.update", "Edit a draft service report: findings, lines and photos"),
    (
        "dms.service_report.sign",
        "Sign a service report (technician and customer) and send a sign link",
    ),
    ("dms.service_report.reopen", "Reopen a signed service report"),
]

# The sub-modules under Services after this one, moved down to make room.
MOVED = {"amc_plan": (5, 6), "maintenance_schedule": (6, 7)}


def add(apps, schema_editor):
    Action = apps.get_model("permissions", "Action")
    AppSection = apps.get_model("permissions", "AppSection")
    Permission = apps.get_model("permissions", "Permission")

    for code, name, order in SPECIAL_ACTIONS:
        Action.objects.update_or_create(
            code=code, defaults={"name": name, "kind": "special", "display_order": order}
        )
    for code, (_before, after) in MOVED.items():
        AppSection.objects.filter(app_id=DMS, code=code).update(display_order=after)

    services = AppSection.objects.get(app_id=DMS, code="services")
    report, _ = AppSection.objects.update_or_create(
        app_id=DMS,
        code="service_report",
        defaults={
            "level": "sub_module",
            "name": "Service Reports",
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
                "group": "Service Reports",
                "label": label,
                "section": report,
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
    AppSection.objects.filter(app_id=DMS, code="service_report").delete()
    for code, (before, _after) in MOVED.items():
        AppSection.objects.filter(app_id=DMS, code=code).update(display_order=before)
    Action.objects.filter(code__in=[code for code, *_rest in SPECIAL_ACTIONS]).delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0040_masters_amc_types")]

    operations = [migrations.RunPython(add, remove)]
