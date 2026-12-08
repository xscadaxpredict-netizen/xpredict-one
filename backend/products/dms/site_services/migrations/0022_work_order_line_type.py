"""
EVERY WORK ORDER LINE IS A SERVICE OR A PART (the owner, 2026-12-03), written
on the line when it is saved, as its price is -- so a service appointment can
take the service lines, whatever later happens to the item.

Lines already there: a Goods item's line becomes a Part, a Service item's a
Service, and a typed line with no item a Service. A TENANT migration
(`migrate_all_tenants`).
"""

from django.db import migrations, models


def type_existing_lines(apps, schema_editor):
    db = schema_editor.connection.alias
    WorkOrderItem = apps.get_model("dms_site_services", "WorkOrderItem")
    WorkOrderItem.objects.using(db).filter(product__item_type="GOODS").update(line_type="PART")


class Migration(migrations.Migration):

    dependencies = [
        ("dms_site_services", "0021_work_orders"),
    ]

    operations = [
        migrations.AddField(
            model_name="workorderitem",
            name="line_type",
            field=models.CharField(
                choices=[("SERVICE", "Service"), ("PART", "Part")],
                default="SERVICE",
                max_length=10,
            ),
        ),
        migrations.RunPython(type_existing_lines, migrations.RunPython.noop),
    ]
