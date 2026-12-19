"""
R4 (the owner, 2026-12-19; 02 "R4 SHAPE"): an organisation AMC type may be
SHARED with territories, as items are. Every type filed at the organisation
(the root) STARTS SHARED, as every territory was offered it until now; that
covers a new organisation's two starting types (`0030`, `0032`) too.

The root is in the CONTROL database, found through the organisation whose
`db_name` is this database, as `0032` does (here always after T2: one root per
organisation). A database no organisation owns has nothing to share.

TENANT migration: `migrate_all_tenants` in production. IDEMPOTENT; the reverse
drops the column.
"""

import uuid

from django.db import connections, migrations, models


def share_the_organisations_types(apps, schema_editor):
    types = apps.get_model("dms_site_services", "AmcPlanType").objects.using(
        schema_editor.connection.alias
    )
    if not types.exists():
        return
    with connections["default"].cursor() as cursor:
        cursor.execute(
            "SELECT t.id FROM organizations_territory t "
            "JOIN organizations_organization o ON o.id = t.organization_id "
            "WHERE o.db_name = %s AND t.is_root = 1",
            [schema_editor.connection.settings_dict["NAME"]],
        )
        roots = [uuid.UUID(str(row[0])) for row in cursor.fetchall()]
    types.filter(territory_id__in=roots).update(shared=True)


class Migration(migrations.Migration):

    dependencies = [
        ("dms_site_services", "0037_record_owner"),
    ]

    operations = [
        migrations.AddField(
            model_name="amcplantype",
            name="shared",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(share_the_organisations_types, migrations.RunPython.noop),
    ]
