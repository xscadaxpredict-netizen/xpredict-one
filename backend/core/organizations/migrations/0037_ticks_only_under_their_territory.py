"""
ONE TERRITORY PER PERSON; "CAN SEE RECORDS OF" ONLY UNDER THEIR OWN (the owner,
2026-12-15).

Drops every tick that is not under its holder's own territory in that app --
beside it, above it, or held by somebody placed nowhere. From now on the
services keep it so: a tick is written only under their place, and any change
of place drops every tick.

Production has none of these (`0036` ticked only below each place, and nobody
could tick by hand there before this ships), so there it changes nothing. On a
laptop it clears what was ticked under the old rules, including the ticks left
on people removed from their territory before the rule existed.

Not reversible in data: the dropped ticks are gone (reversing is a no-op).
Plain `migrate` -- control plane only.
"""

from django.db import migrations


def drop_ticks_outside_their_territory(apps, schema_editor):
    View = apps.get_model("organizations", "MembershipAppViewTerritory")
    Placement = apps.get_model("organizations", "MembershipAppTerritory")

    places: dict = {}
    for placement in Placement.objects.select_related("territory"):
        places.setdefault(placement.app_access_id, []).append(placement.territory.path)

    stale = [
        view.pk
        for view in View.objects.select_related("territory")
        if not any(
            view.territory.path.startswith(path) for path in places.get(view.app_access_id, [])
        )
    ]
    View.objects.filter(pk__in=stale).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("organizations", "0036_territories_a_person_sees"),
    ]

    operations = [
        migrations.RunPython(drop_ticks_outside_their_territory, migrations.RunPython.noop),
    ]
