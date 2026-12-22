"""
NO REGION KIND (the owner, 2026-12-22): the territory tree is the business --
dealers, branches, warehouses; dividing the map is the geography tree's
(Q152). Every other placement rule holds as it was. CONTROL PLANE: a plain
`migrate`.

THE SAFETY STOP: while any organisation still has a region, this STOPS AND
NAMES THEM and changes nothing. Clear them by hand first (the owner's choice):
move each territory under a region up to the organisation (Edit -> Parent
territory), then Delete the region, transferring its records and people to the
organisation. The reverse only widens the choices back.
"""

from django.db import migrations, models


class RegionsStillExist(Exception):
    """A region would be left with no kind it may be."""


def refuse_regions(apps, schema_editor):
    Territory = apps.get_model("organizations", "Territory")
    regions = [
        f"{t.organization.slug}: {t.name}"
        for t in Territory.objects.filter(kind="region")
        .select_related("organization")
        .order_by("organization__slug", "name")
    ]
    if regions:
        lines = [
            "Cannot go on: territories can no longer be regions, and these still are.",
            "Nothing has been changed. Move what is under each one up to the organisation",
            "(Edit -> Parent territory), Delete the region (transferring its records and",
            "people to the organisation), then run migrate again.",
            "",
            *(f"  - {where}" for where in regions),
        ]
        raise RegionsStillExist("\n".join(lines))


class Migration(migrations.Migration):
    dependencies = [
        ("organizations", "0043_custom_dms_roles_at_the_root"),
    ]

    operations = [
        migrations.RunPython(refuse_regions, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="territory",
            name="kind",
            field=models.CharField(
                choices=[
                    ("organisation", "Organisation"),
                    ("dealer", "Dealer"),
                    ("branch", "Branch"),
                    ("warehouse", "Warehouse"),
                ],
                default="dealer",
                max_length=20,
            ),
        ),
    ]
