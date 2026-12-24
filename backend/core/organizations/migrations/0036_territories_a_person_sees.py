"""
THE TERRITORIES A PERSON CAN SEE (T4, the manager's review, the owner
2026-12-12/14): what somebody sees in an app = their places + the territories
ticked for them, EXACTLY -- no longer "each place and everything below it".

BACKFILLED SO NOBODY LOSES SIGHT AT SWITCH-OVER: each grant gets a tick for
every territory BELOW each of its places (the places themselves are seen by
rule, never stored) -- only where that grant's app runs (`TerritoryApp`, T3),
the only places a tick may be. Somebody placed at the organisation gets every
territory running their app. After this, a territory added later is seen by
nobody but the owner until somebody ticks it (decided: exact ticks for
everybody).

Control plane: a plain `migrate`. Backwards drops the table and its ticks.
"""

import uuid

import django.db.models.deletion
from django.db import migrations, models


def tick_everything_below_each_place(apps, schema_editor):
    MembershipAppTerritory = apps.get_model("organizations", "MembershipAppTerritory")
    MembershipAppViewTerritory = apps.get_model("organizations", "MembershipAppViewTerritory")
    Territory = apps.get_model("organizations", "Territory")
    TerritoryApp = apps.get_model("organizations", "TerritoryApp")

    running: dict = {}
    for territory_id, app in TerritoryApp.objects.values_list("territory_id", "app_id"):
        running.setdefault(app, set()).add(territory_id)

    trees: dict = {}
    for pk, org, path in Territory.objects.values_list("id", "organization_id", "path"):
        trees.setdefault(org, []).append((pk, path))

    wanted: dict = {}
    for grant_id, app, org, place_path in MembershipAppTerritory.objects.values_list(
        "app_access_id",
        "app_access__app_id",
        "app_access__membership__organization_id",
        "territory__path",
    ):
        where_app_runs = running.get(app, set())
        for pk, path in trees.get(org, []):
            if path != place_path and path.startswith(place_path) and pk in where_app_runs:
                wanted.setdefault(grant_id, set()).add(pk)

    MembershipAppViewTerritory.objects.bulk_create(
        [
            MembershipAppViewTerritory(id=uuid.uuid4(), app_access_id=grant_id, territory_id=pk)
            for grant_id, territories in wanted.items()
            for pk in territories
        ],
        batch_size=1000,
    )


class Migration(migrations.Migration):
    dependencies = [
        ("organizations", "0035_territory_apps"),
    ]

    operations = [
        migrations.CreateModel(
            name="MembershipAppViewTerritory",
            fields=[
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by_user_id", models.UUIDField(blank=True, editable=False, null=True)),
                ("updated_by_user_id", models.UUIDField(blank=True, editable=False, null=True)),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                (
                    "app_access",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="view_territories",
                        to="organizations.membershipappaccess",
                    ),
                ),
                (
                    "territory",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="viewers",
                        to="organizations.territory",
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("app_access", "territory"), name="grant_unique_view_territory"
                    )
                ],
            },
        ),
        migrations.RunPython(tick_everything_below_each_place, migrations.RunPython.noop),
    ]
