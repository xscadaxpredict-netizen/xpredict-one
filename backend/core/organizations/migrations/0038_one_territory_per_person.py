"""
ONE TERRITORY PER PERSON, THE SAME IN EVERY APP (the owner, 2026-12-16).

From now on every app a person holds sits at the same one territory, or they
sit nowhere. This puts existing people that way, or refuses -- naming them --
where the answer is not obvious.

WHAT IT TIDIES, because nobody chose it: until now every app except DMS was
placed at the organisation automatically ("an app that does not use
territories is always placed at its root"), while `organizations/0027` left
DMS placed nowhere. So nearly everybody holding DMS and another app disagrees
with themselves for no reason anyone decided. Each person's one territory is:

- the organisation, for anybody holding an Admin panel role (it sits there);
- otherwise their DMS place, or nowhere when DMS places them nowhere;
- otherwise (no DMS) the one place their apps share below the organisation.

Apps sitting at the organisation only by the old rule follow that territory --
to nowhere, or to their territory when the app runs there. Nobody gains sight
of DMS records they did not have, except an Admin panel holder whose DMS sat
nowhere: they sit at the organisation in DMS too (decided 2026-12-16).

WHAT IT REFUSES (the owner's choice, Q140 item 5): two real places -- an app at
one territory and another app at a different one, or an Admin panel holder
placed below the organisation, or an app that does not run where the person
works. The migration stops and names them; fix them by hand and run it again.
Nothing is changed when it refuses (one transaction).

A grant whose place changes loses its "Can see records of" ticks, as every
change of place does. Not reversible in data (reversing is a no-op).
Plain `migrate` -- control plane only.
"""

from django.db import migrations

ADMIN = "admin"
DMS = "dms"


def one_territory_per_person(apps, schema_editor):
    Membership = apps.get_model("organizations", "Membership")
    Grant = apps.get_model("organizations", "MembershipAppAccess")
    Placement = apps.get_model("organizations", "MembershipAppTerritory")
    View = apps.get_model("organizations", "MembershipAppViewTerritory")
    Territory = apps.get_model("organizations", "Territory")
    TerritoryApp = apps.get_model("organizations", "TerritoryApp")

    places: dict = {}
    for placement in Placement.objects.select_related("territory"):
        places.setdefault(placement.app_access_id, []).append(placement.territory)
    running = set(TerritoryApp.objects.values_list("territory_id", "app_id"))
    roots = {t.organization_id: t for t in Territory.objects.filter(depth=1)}

    def runs(territory, app):
        return territory.depth == 1 or (territory.pk, app) in running

    refused: list[str] = []
    writes: list[tuple] = []  # (grant, territory or None)

    for membership in Membership.objects.select_related("user"):
        grants = list(Grant.objects.filter(membership=membership))
        if not grants:
            continue
        where = {g.pk: places.get(g.pk, []) for g in grants}
        if len({tuple(sorted(t.pk for t in ts)) for ts in where.values()}) <= 1:
            continue  # already one territory (or none) in every app

        who = membership.user.email
        apps_held = {g.app_id: g for g in grants}
        below = {t.pk: t for ts in where.values() for t in ts if t.depth > 1}

        if ADMIN in apps_held:
            if below:
                refused.append(
                    f"{who}: holds an Admin panel role but works at "
                    f"{', '.join(t.name for t in below.values())}"
                )
                continue
            target = roots[membership.organization_id]
        elif DMS in apps_held:
            dms_places = where[apps_held[DMS].pk]
            target = dms_places[0] if dms_places else None
            others = {pk for pk in below if target is None or pk != target.pk}
            if others:
                refused.append(
                    f"{who}: works at "
                    f"{', '.join(below[pk].name for pk in others)} in another app"
                    + (f" and at {target.name} in DMS" if target else ", nowhere in DMS")
                )
                continue
        else:
            if len(below) > 1:
                refused.append(
                    f"{who}: works at {', '.join(t.name for t in below.values())}"
                )
                continue
            target = next(iter(below.values()))

        blocked = [
            g.app_id
            for g in grants
            if target is not None and not runs(target, g.app_id)
        ]
        if blocked:
            refused.append(
                f"{who}: holds {', '.join(sorted(blocked))}, which does not run at {target.name}"
            )
            continue
        for g in grants:
            now = {t.pk for t in where[g.pk]}
            if now != ({target.pk} if target else set()):
                writes.append((g, target))

    if refused:
        raise RuntimeError(
            "ONE TERRITORY PER PERSON (2026-12-16): these people work at two places, or "
            "hold an app their territory does not run. Fix them by hand (remove them from "
            "one territory, or take the app away), then migrate again. Nothing was "
            "changed.\n  " + "\n  ".join(refused)
        )

    for grant, target in writes:
        View.objects.filter(app_access=grant).delete()
        Placement.objects.filter(app_access=grant).delete()
        if target is not None:
            Placement.objects.create(app_access=grant, territory=target)


class Migration(migrations.Migration):
    dependencies = [
        ("organizations", "0037_ticks_only_under_their_territory"),
    ]

    operations = [
        migrations.RunPython(one_territory_per_person, migrations.RunPython.noop),
    ]
