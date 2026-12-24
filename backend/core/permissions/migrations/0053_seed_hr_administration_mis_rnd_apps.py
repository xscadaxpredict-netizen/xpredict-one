"""
Seed four new apps -- HR, Administration, MIS, Research & Development -- and
switch them on for every organisation, so their tiles appear at once (the
owner, 2026-12-21: "create apps ... content empty as of now").

No permissions and no roles: none are built for any app but DMS yet (the
owner, 2026-12-16).

The Admin panel's row (`admin`) is renamed "Administration" -> "Admin panel":
the new "Administration" app is the business's day-to-day running (help desk,
reception, the office), and two apps must not share a name. The frontend
already called it "Admin panel".
"""

from __future__ import annotations

from typing import ClassVar

from django.db import migrations

NEW_APPS = [
    # code, name, unit_aware, display_order
    ("hr", "HR", False, 8),
    ("administration", "Administration", False, 9),
    ("mis", "MIS", False, 10),
    ("rnd", "Research & Development", False, 11),
]


def seed(apps, schema_editor):
    App = apps.get_model("permissions", "App")
    Organization = apps.get_model("organizations", "Organization")
    AppSubscription = apps.get_model("billing", "AppSubscription")

    App.objects.filter(code="admin").update(name="Admin panel")

    for code, name, unit_aware, display_order in NEW_APPS:
        app_obj, _ = App.objects.update_or_create(
            code=code,
            defaults={"name": name, "unit_aware": unit_aware, "display_order": display_order},
        )
        for org in Organization.objects.all():
            AppSubscription.objects.update_or_create(
                organization=org, app=app_obj, defaults={"status": "ACTIVE"}
            )


def unseed(apps, schema_editor):
    App = apps.get_model("permissions", "App")
    AppSubscription = apps.get_model("billing", "AppSubscription")
    codes = [code for code, *_ in NEW_APPS]
    AppSubscription.objects.filter(app_id__in=codes).delete()
    App.objects.filter(code__in=codes).delete()
    App.objects.filter(code="admin").update(name="Administration")


class Migration(migrations.Migration):
    dependencies: ClassVar[list[tuple[str, str]]] = [
        ("permissions", "0052_merge_sms_app_and_role_territory"),
        ("billing", "0003_app_foreign_key"),
        ("organizations", "0001_initial"),
    ]

    operations: ClassVar[list] = [
        migrations.RunPython(seed, unseed),
    ]
