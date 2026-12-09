"""
MISSED VISITS CAN BE SKIPPED (the owner, 2026-12-08): a schedule keeps the
dates skipped on purpose, with why. TENANT migration -- `migrate_all_tenants`.
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("dms_site_services", "0033_schedule_responsible_person"),
    ]

    operations = [
        migrations.AddField(
            model_name="maintenanceschedule",
            name="skipped_visits",
            field=models.JSONField(blank=True, default=list),
        ),
    ]
