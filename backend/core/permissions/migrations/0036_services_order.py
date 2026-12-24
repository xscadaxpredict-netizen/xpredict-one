"""
SERVICES' SUB-MODULES REORDERED (the owner, 2026-12-03): Assets, Requests,
Work Orders -- the machine first, then what is asked about it, then the job.
Only `display_order` moves; no permission changes. Control plane: a plain
`migrate`.
"""

from __future__ import annotations

from django.db import migrations

DMS = "dms"
ORDER = {"asset": 1, "request": 2, "work_order": 3}
BEFORE = {"request": 1, "work_order": 2, "asset": 3}


def _set(apps, order):
    AppSection = apps.get_model("permissions", "AppSection")
    for code, position in order.items():
        AppSection.objects.filter(app_id=DMS, code=code).update(display_order=position)


def forward(apps, schema_editor):
    _set(apps, ORDER)


def backward(apps, schema_editor):
    _set(apps, BEFORE)


class Migration(migrations.Migration):
    dependencies = [("permissions", "0035_services_work_orders")]

    operations = [migrations.RunPython(forward, backward)]
