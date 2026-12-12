"""
AMC TYPES ARE FILED AT A TERRITORY (the owner, 2026-12-08: "the types created
by the territory are shown only to its own territory"). TENANT migration --
`migrate_all_tenants`.

1. `territory_id` is added, empty at first.
2. EVERY TYPE THAT EXISTS GOES TO THE ORGANISATION'S DMS ROOT, so it stays
   offered everywhere, exactly as before. The root is in the CONTROL database,
   found through the organisation whose `db_name` is this database, read on its
   own connection (as `dms_sales/0018` reads territory codes). Signup makes the
   DMS root before the tenant database is built (`sign_up()`), so a new
   organisation's two starting types (`0030`) land there too.
   A database no organisation owns (the test database) has nobody to give
   them to: its types are dropped -- refused, by name, if any plan is on one.
3. `territory_id` becomes required, and the name is unique PER TERRITORY.

Reverse: the rule goes back to one name per organisation and the column goes;
it fails if two territories have since made types of the same name.
"""

import uuid

from django.db import connections, migrations, models


def file_at_the_root(apps, schema_editor):
    alias = schema_editor.connection.alias
    AmcPlanType = apps.get_model("dms_site_services", "AmcPlanType")
    unfiled = AmcPlanType.objects.using(alias).filter(territory_id__isnull=True)
    if not unfiled.exists():
        return
    db_name = schema_editor.connection.settings_dict["NAME"]
    control = connections["default"]
    with control.cursor() as cursor:
        # THE CONTROL DATABASE IS READ AS IT IS NOW, not as it stood when this
        # was written: from 2026-11-24 to T2 (`organizations/0034`, 2026-12-12)
        # every app had its own root and DMS's was asked for by `app`; since
        # T2 there is one root per organisation and no `app` column. A tenant
        # built today (a sign-up) runs this against the new shape, one still
        # catching up may run it against the old -- both are answered.
        columns = {
            column.name
            for column in control.introspection.get_table_description(
                cursor, "organizations_territory"
            )
        }
        if "app" in columns:
            cursor.execute(
                "SELECT t.id FROM organizations_territory t "
                "JOIN organizations_organization o ON o.id = t.organization_id "
                "WHERE o.db_name = %s AND t.app = %s AND t.is_root = 1",
                [db_name, "dms"],
            )
        else:
            cursor.execute(
                "SELECT t.id FROM organizations_territory t "
                "JOIN organizations_organization o ON o.id = t.organization_id "
                "WHERE o.db_name = %s AND t.is_root = 1",
                [db_name],
            )
        row = cursor.fetchone()
    if row is None:
        AmcPlan = apps.get_model("dms_site_services", "AmcPlan")
        if AmcPlan.objects.using(alias).exists():
            raise RuntimeError(
                f"No organisation's DMS root found for database {db_name!r}, and AMC plans "
                "exist: cannot decide where its AMC types belong."
            )
        unfiled.delete()
        return
    unfiled.update(territory_id=uuid.UUID(str(row[0])))


class Migration(migrations.Migration):

    dependencies = [
        ("dms_site_services", "0031_amc_plan_type_required"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="amcplantype",
            name="uq_amc_plan_type_name",
        ),
        migrations.AddField(
            model_name="amcplantype",
            name="territory_id",
            field=models.UUIDField(db_index=True, null=True),
        ),
        migrations.RunPython(file_at_the_root, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="amcplantype",
            name="territory_id",
            field=models.UUIDField(db_index=True),
        ),
        migrations.AddConstraint(
            model_name="amcplantype",
            constraint=models.UniqueConstraint(
                fields=("territory_id", "name"), name="uq_amc_plan_type_territory_name"
            ),
        ),
    ]
