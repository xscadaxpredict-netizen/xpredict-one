"""
SMS'S RECORDS BELONG TO A TERRITORY (the owner, 2026-12-24): `App.unit_aware` on.

SMS read the person's DMS grant until now. From here it reads their own SMS
one, and this column is what makes `resolve_allowed_territories()` look at its
place and ticks -- for an app without it the answer is "no filter", which would
show every territory's records to everybody in SMS. It ships with the same
commit's `_APPS_WITH_A_PEOPLE_TEST` (whose records) for the same reason.

CONTROL PLANE: a plain `migrate`.
"""

from django.db import migrations


def _set(value):
    def run(apps, schema_editor):
        apps.get_model("permissions", "App").objects.filter(code="sms").update(unit_aware=value)

    return run


class Migration(migrations.Migration):
    dependencies = [("permissions", "0056_sms_permissions")]

    operations = [migrations.RunPython(_set(True), _set(False))]
