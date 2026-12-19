"""
Q123 (the owner, 2026-12-19): the AMC quotations and sales orders made before
they named the organisation's own types (`dms_sales/0053`) are linked to the
type of the SAME NAME (case ignored): their territory's own, else one the
organisation shares. Where no type has that name any more the record keeps its
wording and names no type.

TENANT migration: `migrate_all_tenants` in production. IDEMPOTENT (only records
with a name and no type); nothing to undo, as `dms_sales/0053` drops the column.
"""

from django.db import migrations


def link_by_name(apps, schema_editor):
    alias = schema_editor.connection.alias
    types = apps.get_model("dms_site_services", "AmcPlanType").objects.using(alias)
    own, shared = {}, {}
    for type_id, territory_id, name, is_shared in types.values_list(
        "id", "territory_id", "name", "shared"
    ):
        own[(territory_id, name.lower())] = type_id
        if is_shared:
            shared[name.lower()] = type_id
    for model in ("Quotation", "SalesOrder"):
        rows = apps.get_model("dms_sales", model).objects.using(alias)
        unlinked = rows.filter(amc_type_id=None).exclude(amc_type="")
        for pk, territory_id, name in list(
            unlinked.values_list("pk", "territory_id", "amc_type")
        ):
            found = own.get((territory_id, name.lower())) or shared.get(name.lower())
            if found:
                rows.filter(pk=pk).update(amc_type_id=found)


class Migration(migrations.Migration):

    dependencies = [
        ("dms_site_services", "0038_amc_type_shared"),
        ("dms_sales", "0053_amc_type_of_the_organisation"),
    ]

    operations = [
        migrations.RunPython(link_by_name, migrations.RunPython.noop),
    ]
