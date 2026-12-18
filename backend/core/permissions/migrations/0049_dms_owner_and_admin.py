"""
DMS'S TWO BUILT-IN ROLES (the owner, 2026-12-17; 02 "DMS ROLES: TWO BUILT-INS"):

- `dms.owner` "DMS Owner": every DMS permission. Given to the organisation's
  owner at sign-up (`OWNER_SEED_ROLE`) in place of Group operations, and never
  to anybody else (the services refuse it). The owner still holds everything
  by rule; this makes it visible and named.
- `dms.admin` "DMS Admin": every DMS permission, DMS settings included. Given
  to invited people, at any territory.

Both hold every DMS permission that SURVIVES `0050` -- the car-dealer
leftovers it deletes are not given to them. EVERY LATER MIGRATION THAT ADDS A
DMS PERMISSION ADDS IT TO BOTH (as Organisation admin holds every `admin.*`);
`tests/test_dms_builtin_roles.py` fails if one forgets.

Then `organizations/0042` moves each owner's DMS grant onto DMS Owner, and
`0050` deletes the eight old built-in roles. WRITTEN OUT, NOT IMPORTED
(`tests/test_migration_history.py`); `catalogue.py` mirrors it. Control plane:
a plain `migrate`.
"""

from __future__ import annotations

from django.db import migrations

DMS = "dms"

ROLES = [
    (
        "dms.owner",
        "DMS Owner",
        0,
        "The organisation's owner: everything in DMS. Held by the owner alone.",
    ),
    (
        "dms.admin",
        "DMS Admin",
        1,
        "Runs DMS: every module, its users, roles and settings.",
    ),
]

# What `0050` deletes: never given to the new roles.
RETIRED = [
    "dms.vehicle.create",
    "dms.vehicle.update",
    "dms.vehicle.view",
    "dms.jobcard.close",
    "dms.jobcard.create",
    "dms.jobcard.export",
    "dms.jobcard.update",
    "dms.jobcard.view",
    "dms.appointment.cancel",
    "dms.appointment.create",
    "dms.appointment.update",
    "dms.appointment.view",
    "dms.store_order.create",
    "dms.store_order.manage",
    "dms.order.export",
    "dms.ticket.export",
    "dms.enquiry.export",
    "dms.quotation.export",
]


def forward(apps, schema_editor):
    Role = apps.get_model("permissions", "Role")
    Permission = apps.get_model("permissions", "Permission")
    RolePermission = apps.get_model("permissions", "RolePermission")

    permissions = list(Permission.objects.filter(app_id=DMS).exclude(code__in=RETIRED))
    for code, name, order, summary in ROLES:
        role, _ = Role.objects.update_or_create(
            app_id=DMS,
            code=code,
            defaults={
                "name": name,
                "level": "org",
                "summary": summary,
                "display_order": order,
                "organization_id": None,
            },
        )
        for permission in permissions:
            RolePermission.objects.get_or_create(role=role, permission=permission)


def backward(apps, schema_editor):
    # Best effort: refused by the PROTECT keys while anybody holds them, which
    # is right -- `organizations/0042`'s reverse leaves the owners on DMS Owner.
    apps.get_model("permissions", "Role").objects.filter(
        app_id=DMS, code__in=[code for code, *_ in ROLES]
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("permissions", "0048_admin_position")]

    operations = [migrations.RunPython(forward, backward)]
