"""
A PURCHASE ORDER IS SOMEBODY'S (the owner, 2026-12-11; who-sees-what step 2,
piece 2b-2b): `owner_user_id`, like the other main records -- and every
purchase order that exists gets its MAKER as owner (the owner: "yes"), so
nobody loses sight of one they made. TENANT migration -- `migrate_all_tenants`.
"""

from django.db import migrations, models
from django.db.models import F


def maker_is_owner(apps, schema_editor):
    alias = schema_editor.connection.alias
    PurchaseOrder = apps.get_model("dms_purchase", "PurchaseOrder")
    PurchaseOrder.objects.using(alias).filter(owner_user_id__isnull=True).update(
        owner_user_id=F("created_by_user_id")
    )


class Migration(migrations.Migration):

    dependencies = [
        ("dms_purchase", "0002_alter_purchaseorder_vendor"),
    ]

    operations = [
        migrations.AddField(
            model_name="purchaseorder",
            name="owner_user_id",
            field=models.UUIDField(blank=True, null=True),
        ),
        migrations.RunPython(maker_is_owner, migrations.RunPython.noop),
    ]
