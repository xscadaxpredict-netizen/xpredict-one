"""
EVERY MAIN RECORD HAS AN OWNER (the owner, 2026-12-09): `owner_user_id` on
assets, requests, work orders, service appointments, service reports and AMC
plans -- every one that exists gets its creator. A FIELD ONLY: it decides
nothing about who sees a record yet. Scheduled Maintenance's RESPONSIBLE PERSON
IS ITS OWNER (the owner's decision): renamed, nothing else changes. TENANT
migration -- `migrate_all_tenants`.
"""

from django.db import migrations, models
from django.db.models import F

MODELS = (
    "asset",
    "servicerequest",
    "workorder",
    "serviceappointment",
    "appointmentreport",
    "amcplan",
)


def creator_is_owner(apps, schema_editor):
    alias = schema_editor.connection.alias
    for name in MODELS:
        model = apps.get_model("dms_site_services", name)
        model.objects.using(alias).filter(owner_user_id__isnull=True).update(
            owner_user_id=F("created_by_user_id")
        )


class Migration(migrations.Migration):

    dependencies = [
        ("dms_site_services", "0036_report_file_paths"),
    ]

    operations = [
        migrations.RenameField(
            model_name="maintenanceschedule",
            old_name="responsible_user_id",
            new_name="owner_user_id",
        ),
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
