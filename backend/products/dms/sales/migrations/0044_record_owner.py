"""
EVERY MAIN RECORD HAS AN OWNER (the owner, 2026-12-09): `owner_user_id` on
customers, enquiries, quotations, sales orders, techno-commercial documents and
agent payouts. A FIELD ONLY -- it decides nothing about who sees a record yet.
Every record that exists gets its creator as its owner. TENANT migration --
`migrate_all_tenants`.
"""

from django.db import migrations, models
from django.db.models import F

MODELS = (
    "customer",
    "enquiry",
    "quotation",
    "salesorder",
    "technocommercialdocument",
    "agentpayout",
)


def creator_is_owner(apps, schema_editor):
    alias = schema_editor.connection.alias
    for name in MODELS:
        model = apps.get_model("dms_sales", name)
        model.objects.using(alias).filter(owner_user_id__isnull=True).update(
            owner_user_id=F("created_by_user_id")
        )


class Migration(migrations.Migration):

    dependencies = [
        ("dms_sales", "0043_order_from_and_to"),
    ]

    operations = [
        *(
            migrations.AddField(
                model_name=name,
                name="owner_user_id",
                field=models.UUIDField(blank=True, null=True),
            )
            for name in MODELS
        ),
        migrations.RunPython(creator_is_owner, migrations.RunPython.noop),
    ]
