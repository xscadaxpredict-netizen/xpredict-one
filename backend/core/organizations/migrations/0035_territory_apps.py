"""
APPS PER TERRITORY (T3, the manager's review, the owner 2026-12-12): a
territory lists the apps that run there, each territory on its own.

SEEDED SO NOTHING CHANGES AT SWITCH-OVER: every territory below the
organisation was DMS's (one tree since T2a, made from DMS's), DMS people sit
at them and DMS records are filed at them -- so DMS is switched on at every
one. Nobody is placed below the organisation in any other app (the "DMS only"
rule refused it), so nothing else is switched on. The organisation itself
holds no rows: it runs every subscribed app by rule.

Control plane: a plain `migrate`. Backwards drops the table, and with it the
switches -- the rules that read them go back with the code.
"""

import uuid

import django.db.models.deletion
from django.db import migrations, models

DMS = "dms"


def switch_on_dms_everywhere(apps, schema_editor):
    App = apps.get_model("permissions", "App")
    Territory = apps.get_model("organizations", "Territory")
    TerritoryApp = apps.get_model("organizations", "TerritoryApp")

    if not App.objects.filter(code=DMS).exists():
        return  # a database with no DMS has no DMS territories to switch on
    TerritoryApp.objects.bulk_create(
        [
            TerritoryApp(id=uuid.uuid4(), territory_id=territory_id, app_id=DMS)
            for territory_id in Territory.objects.filter(depth__gt=1).values_list(
                "id", flat=True
            )
        ]
    )


class Migration(migrations.Migration):
    dependencies = [
        ("organizations", "0034_one_territory_tree"),
        ("permissions", "0045_admin_territory_management"),
    ]

    operations = [
        migrations.CreateModel(
            name="TerritoryApp",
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
                    "app",
                    models.ForeignKey(
                        db_column="app",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="permissions.app",
                        to_field="code",
                    ),
                ),
                (
                    "territory",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="apps",
                        to="organizations.territory",
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("territory", "app"), name="territory_app_unique"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("app", "admin"), _negated=True),
                        name="territory_app_never_admin",
                    ),
                ],
            },
        ),
        migrations.RunPython(switch_on_dms_everywhere, migrations.RunPython.noop),
    ]
