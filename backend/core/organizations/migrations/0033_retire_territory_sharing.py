"""
DATA SHARING DOWN IS RETIRED (the owner, 2026-12-12, after the manager's review
of Territory Management): the territories a person can see will be CHOSEN per
person (piece T4), which replaces a territory sharing a sub-module with the
people below it. The table goes; no screen ever wrote to it, so it is empty
everywhere. CONTROL PLANE -- a plain `migrate` in production.
"""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("organizations", "0032_territory_sharing"),
    ]

    operations = [
        migrations.DeleteModel(
            name="TerritorySharing",
        ),
    ]
