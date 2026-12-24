"""
R2 (the owner, 2026-12-18; 02 "R2 SHAPE"), after `permissions/0051`: every
existing custom role of every app but the Admin panel (DMS's, in practice --
no other app could build one yet) belongs to its organisation -- the root of the one
territory tree -- and STARTS SHARED WITH TERRITORIES, so nothing changes for
anybody: territory admins could give them before, and still can. The owner may
switch any of them off. CONTROL PLANE: a plain `migrate`.

IDEMPOTENT (only roles with no territory yet). The reverse clears both fields.
"""

from django.db import migrations

# Every app but the Admin panel (the owner, 2026-12-18), spelled out here
# rather than imported: a migration never reads live code.
NOT_TERRITORY_APPS = ["admin"]


def to_the_root(apps, schema_editor):
    Role = apps.get_model("permissions", "Role")
    Territory = apps.get_model("organizations", "Territory")
    roots = dict(
        Territory.objects.filter(depth=1).values_list("organization_id", "id")
    )
    for role in Role.objects.exclude(app_id__in=NOT_TERRITORY_APPS).filter(
        organization_id__isnull=False,
        territory_id__isnull=True,
    ):
        root = roots.get(role.organization_id)
        if root is None:
            # An organisation with no tree cannot exist (sign-up makes it), so
            # a role without one is left alone rather than guessed at.
            continue
        role.territory_id = root
        role.shared = True
        role.save(update_fields=["territory_id", "shared"])


def back(apps, schema_editor):
    Role = apps.get_model("permissions", "Role")
    Role.objects.exclude(app_id__in=NOT_TERRITORY_APPS).update(territory_id=None, shared=False)


class Migration(migrations.Migration):
    dependencies = [
        ("organizations", "0042_owners_hold_dms_owner"),
        ("permissions", "0051_role_territory"),
    ]

    operations = [migrations.RunPython(to_the_root, back)]
