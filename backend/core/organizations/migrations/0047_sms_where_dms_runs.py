"""
SMS RUNS WHEREVER DMS RUNS (the owner, 2026-12-24), so nothing moves at the
switch-over: SMS read the person's DMS grant until now, and its records were
filed at DMS's territories without SMS being switched on there. An app's people
are placed, and its records filed, only where it runs.

Only in organisations that subscribe to SMS. A territory already running it is
left alone, so this is SAFE TO REPEAT. DMS runs only where its parent runs it,
so SMS, copied from it, does too. From here each territory's apps are switched
on and off by hand, one by one, as before.

CONTROL PLANE: a plain `migrate`. The reverse does nothing: by then people may
have been placed in SMS there, and which switches were this migration's is not
recorded.
"""

import uuid

from django.db import migrations


def switch_on(apps, schema_editor):
    AppSubscription = apps.get_model("billing", "AppSubscription")
    TerritoryApp = apps.get_model("organizations", "TerritoryApp")
    having_sms = AppSubscription.objects.filter(app_id="sms", status="active").values(
        "organization_id"
    )
    already = TerritoryApp.objects.filter(app_id="sms").values("territory_id")
    running_dms = (
        TerritoryApp.objects.filter(app_id="dms", territory__organization_id__in=having_sms)
        .exclude(territory_id__in=already)
        .values_list("territory_id", flat=True)
    )
    TerritoryApp.objects.bulk_create(
        [
            TerritoryApp(id=uuid.uuid4(), territory_id=territory_id, app_id="sms")
            for territory_id in list(running_dms)
        ]
    )


class Migration(migrations.Migration):
    dependencies = [
        ("organizations", "0046_owners_hold_sms_owner"),
        ("permissions", "0057_sms_uses_territories"),
        ("billing", "0003_app_foreign_key"),
    ]

    operations = [migrations.RunPython(switch_on, migrations.RunPython.noop)]
