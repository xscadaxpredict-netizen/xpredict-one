"""
AN ADMIN ROLE FOR SMS, ACCOUNTS, INVENTORY, PROCUREMENT AND E-COMMERCE (the
owner, 2026-12-24).

An app is given to somebody WITH A ROLE, and these five had none (Q146), so
nobody but the owner -- who holds every app by rule -- could be given them. The
same day their addresses began refusing whoever has not been given the app
(`OrgScopedAPIView._require_app()`), which made that gap matter.

NO PERMISSIONS: none exist for these apps yet, so holding the app is holding
everything in it. Each app's own permissions join its Admin when they are built
(SMS's first), as every later DMS permission joins DMS Admin.

HR, Administration, MIS and R&D are empty (a Dashboard each) and get theirs with
their first real page. WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`);
`catalogue.py` mirrors it. Control plane: a plain `migrate`. IDEMPOTENT.
"""

from __future__ import annotations

from django.db import migrations

ROLES = [
    # app, name
    ("sms", "SMS"),
    ("accounts", "Accounts"),
    ("inventory", "Inventory"),
    ("procurement", "Procurement"),
    ("ecommerce", "E-commerce"),
]


def forward(apps, schema_editor):
    Role = apps.get_model("permissions", "Role")
    for app, name in ROLES:
        Role.objects.update_or_create(
            app_id=app,
            code=f"{app}.admin",
            defaults={
                "name": f"{name} Admin",
                "level": "org",
                "summary": f"Runs {name}: everything in it.",
                "display_order": 1,
                "organization_id": None,
            },
        )


def backward(apps, schema_editor):
    # Refused by the PROTECT keys while anybody holds one, which is right.
    apps.get_model("permissions", "Role").objects.filter(
        code__in=[f"{app}.admin" for app, _ in ROLES]
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0054_merge_geography_and_new_apps")]

    operations = [migrations.RunPython(forward, backward)]
