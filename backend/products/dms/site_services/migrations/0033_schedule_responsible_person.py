"""
A SCHEDULED MAINTENANCE HAS A RESPONSIBLE PERSON (the owner, 2026-12-08): the
daily run makes each visit's work order and appointment in their name. TENANT
migration -- `migrate_all_tenants`. Every schedule that exists gets its creator.
"""

from django.db import migrations, models


def creator_is_responsible(apps, schema_editor):
    alias = schema_editor.connection.alias
    Schedule = apps.get_model("dms_site_services", "MaintenanceSchedule")
    for schedule in Schedule.objects.using(alias).filter(responsible_user_id__isnull=True):
        schedule.responsible_user_id = schedule.created_by_user_id
        schedule.save(update_fields=["responsible_user_id"])


class Migration(migrations.Migration):

    dependencies = [
        ("dms_site_services", "0032_amc_types_at_a_territory"),
    ]

    operations = [
        migrations.AddField(
            model_name="maintenanceschedule",
            name="responsible_user_id",
            field=models.UUIDField(blank=True, null=True),
        ),
        migrations.RunPython(creator_is_responsible, migrations.RunPython.noop),
    ]
