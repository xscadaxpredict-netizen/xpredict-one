"""
ONE TERRITORY TREE PER ORGANISATION AGAIN (T2, the owner 2026-12-12, after the
manager's review of Territory Management) -- reversing `0024`-`0026`'s one tree
per app. CONTROL PLANE: a plain `migrate`.

1. DMS'S TREE BECOMES THE ORGANISATION'S TREE: same ids, same paths, so every
   grant and every tenant record still points at the same boxes.
2. EVERY OTHER APP'S ROOT GOES. The Admin panel's, CRM's and the other apps'
   roots never had anything below them (only DMS draws territories, C82); their
   people were placed AT them, meaning "organisation-wide in this app". Those
   placements move to the one root -- the same meaning -- and the roots are
   deleted. An organisation with no DMS root keeps its oldest root instead.
3. THE SAFETY STOP: if another app's root HAS territories under it, this stops
   and names them rather than guessing where their people belong.

Then the column goes and the database rules become per organisation again:
one root, unique codes, unique names. `app` is first given a default ("dms") so
the reverse can add it back.

IDEMPOTENT, because MySQL does not roll a failed migration back (C39). The
reverse brings the column back with every box in DMS's tree; the other apps'
roots are made again on first use (`root_for()`), and their people stay at the
organisation's root -- `0025` moves them when re-applied forward.
"""

from django.db import migrations, models

DMS = "dms"


class AppTerritoriesInTheWay(RuntimeError):
    pass


def one_tree(apps, schema_editor):
    Territory = apps.get_model("organizations", "Territory")
    MembershipAppTerritory = apps.get_model("organizations", "MembershipAppTerritory")

    roots = Territory.objects.filter(is_root=True).order_by("organization_id", "path")
    by_org: dict = {}
    for root in roots:
        by_org.setdefault(root.organization_id, []).append(root)

    for organization_id, org_roots in by_org.items():
        keep = next((r for r in org_roots if r.app_id == DMS), org_roots[0])
        for other in org_roots:
            if other.pk == keep.pk:
                continue
            below = list(
                Territory.objects.filter(
                    organization_id=organization_id, path__startswith=other.path, depth__gt=1
                ).values_list("name", flat=True)[:10]
            )
            if below:
                raise AppTerritoriesInTheWay(
                    f"Organisation {organization_id}: the {other.app_id!r} tree has territories "
                    f"under its root ({', '.join(below)}). Move or delete them first; T2 merges "
                    "only roots that hold people, not territories."
                )
            for placement in MembershipAppTerritory.objects.filter(territory=other):
                taken = MembershipAppTerritory.objects.filter(
                    app_access_id=placement.app_access_id, territory=keep
                ).exists()
                if taken:
                    placement.delete()
                else:
                    placement.territory_id = keep.pk
                    placement.save(update_fields=["territory"])
            other.delete()
        if keep.app_id != DMS:
            # No DMS root in this organisation: the kept root becomes the tree's
            # top, carrying the head office's code the way sign-up gives it.
            Territory.objects.filter(pk=keep.pk).update(app_id=DMS, code=keep.code or "HOF")


class Migration(migrations.Migration):
    dependencies = [("organizations", "0033_retire_territory_sharing")]

    operations = [
        migrations.RunPython(one_tree, migrations.RunPython.noop),
        migrations.RemoveConstraint(model_name="territory", name="territory_one_root_per_org_app"),
        migrations.RemoveConstraint(model_name="territory", name="territory_unique_org_app_code"),
        migrations.RemoveConstraint(model_name="territory", name="territory_unique_org_app_name"),
        migrations.AlterField(
            model_name="territory",
            name="app",
            field=models.ForeignKey(
                db_column="app",
                default=DMS,
                on_delete=models.deletion.PROTECT,
                related_name="+",
                to="permissions.app",
                to_field="code",
            ),
        ),
        migrations.RemoveField(model_name="territory", name="app"),
        migrations.AddConstraint(
            model_name="territory",
            constraint=models.UniqueConstraint(
                fields=("organization", "is_root"), name="territory_one_root_per_org"
            ),
        ),
        migrations.AddConstraint(
            model_name="territory",
            constraint=models.UniqueConstraint(
                fields=("organization", "code"), name="territory_unique_org_code"
            ),
        ),
        migrations.AddConstraint(
            model_name="territory",
            constraint=models.UniqueConstraint(
                fields=("organization", "name"), name="territory_unique_org_name"
            ),
        ),
    ]
