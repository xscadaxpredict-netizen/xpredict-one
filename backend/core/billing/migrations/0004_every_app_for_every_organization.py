"""
Switch every app on for the organizations that signed up without them (the
owner, 2026-12-26: "by default all apps should be visible").

Until today sign-up subscribed a new organization to DMS alone, and the other
apps were switched on only by the migrations that seeded them
(`permissions/0043`, `0045`, `0053`) -- for whoever existed on that day. Sign-up
does it for everybody now (`DEFAULT_SUBSCRIBED_APPS`); this catches up the ones
in between.

A SUBSCRIPTION THAT IS ALREADY THERE IS LEFT ALONE, whatever it says: a
cancelled one was somebody's decision.

Going back does nothing: which rows were added here cannot be told from the
ones that were there before. Control plane: a plain `migrate`.
"""

from __future__ import annotations

from typing import ClassVar

from django.db import migrations

# Written out, not read from `AppCode`. Not `admin` (never sold, C40) and not
# `crm` (not built yet).
APPS = [
    "dms",
    "ecommerce",
    "accounts",
    "inventory",
    "procurement",
    "sms",
    "hr",
    "administration",
    "mis",
    "rnd",
]


def switch_on(apps, schema_editor):
    App = apps.get_model("permissions", "App")
    Organization = apps.get_model("organizations", "Organization")
    AppSubscription = apps.get_model("billing", "AppSubscription")

    known = set(App.objects.filter(code__in=APPS).values_list("code", flat=True))
    for organization in Organization.objects.all():
        for code in APPS:
            if code in known:
                AppSubscription.objects.get_or_create(
                    organization=organization, app_id=code, defaults={"status": "active"}
                )


class Migration(migrations.Migration):
    dependencies: ClassVar[list[tuple[str, str]]] = [
        ("billing", "0003_app_foreign_key"),
        ("permissions", "0054_merge_geography_and_new_apps"),
        ("organizations", "0045_geography"),
    ]

    operations: ClassVar[list] = [
        migrations.RunPython(switch_on, migrations.RunPython.noop),
    ]
