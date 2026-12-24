"""
ORGANISATION-ONLY PERMISSIONS (the owner, 2026-12-16; TB1, territory admins).

An Admin panel role may now be held at a territory -- a territory admin. Some
permissions only make sense for the whole organisation: turning apps on
(App Management), building, editing and deleting roles, and Add User in the
Admin panel. A role holding any of them is never given to somebody placed
below the organisation (`grant_app_access()` / `_place_person()` refuse,
naming them). The built-in Organisation admin holds them all, so it stays at
the organisation by the same rule.

Adds `Permission.organisation_only` and sets it on those five.

WRITTEN OUT, NOT IMPORTED (`tests/test_migration_history.py`); `catalogue.py`
mirrors the list as `ORGANISATION_ONLY`. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations, models

ORGANISATION_ONLY = [
    "admin.application.create",
    "admin.role.create",
    "admin.role.update",
    "admin.role.delete",
    "admin.user.create",
]


def forward(apps, schema_editor):
    Permission = apps.get_model("permissions", "Permission")
    Permission.objects.filter(code__in=ORGANISATION_ONLY).update(organisation_only=True)


class Migration(migrations.Migration):
    dependencies = [
        ("permissions", "0046_admin_territory_assign_people"),
    ]

    operations = [
        migrations.AddField(
            model_name="permission",
            name="organisation_only",
            field=models.BooleanField(
                default=False,
                db_default=False,
                help_text=(
                    "Only for the whole organisation (the owner, 2026-12-16): a role holding it "
                    "is never given to somebody placed below the organisation."
                ),
            ),
        ),
        migrations.RunPython(forward, migrations.RunPython.noop),
    ]
