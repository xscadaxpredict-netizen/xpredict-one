"""
THE TOP OF EVERY POSITION CHART IS THE OWNER POSITION (the owner, 2026-11-27).

Until now the top stored no name and showed the organisation's. It is a
position called "Owner" now, which the owner holds by rule. New charts get the
name when the top is made (`PositionManager._root_fields`); this names the
tops that already exist. A position already called "Owner" in that chart (one
name per chart, ignoring case) is renamed "Owner (2)" first, so the two never
clash.

Control plane: a plain `migrate`. Reverse: the tops lose the name again.
"""

from django.db import migrations

OWNER = "Owner"


def name_the_tops(apps, schema_editor):
    Position = apps.get_model("organizations", "Position")
    for top in Position.objects.filter(is_root=True).exclude(name=OWNER):
        Position.objects.filter(
            organization_id=top.organization_id,
            app_id=top.app_id,
            is_root__isnull=True,
            name__iexact=OWNER,
        ).update(name=f"{OWNER} (2)")
        Position.objects.filter(pk=top.pk).update(name=OWNER)


def unname_the_tops(apps, schema_editor):
    Position = apps.get_model("organizations", "Position")
    Position.objects.filter(is_root=True).update(name="")


class Migration(migrations.Migration):
    dependencies = [("organizations", "0029_dms_root_code")]

    operations = [migrations.RunPython(name_the_tops, unname_the_tops)]
