"""
Seed the SMS (Service Management System) app and activate it for existing
organizations so users can open SMS from the launcher.
"""

from __future__ import annotations

from typing import ClassVar

from django.db import migrations

SMS_APP = ("sms", "SMS", False, 7)


def seed(apps, schema_editor):
    App = apps.get_model("permissions", "App")
    Organization = apps.get_model("organizations", "Organization")
    AppSubscription = apps.get_model("billing", "AppSubscription")

    code, name, unit_aware, display_order = SMS_APP
    app_obj, _ = App.objects.update_or_create(
        code=code,
        defaults={"name": name, "unit_aware": unit_aware, "display_order": display_order},
    )

    for org in Organization.objects.all():
        AppSubscription.objects.update_or_create(
            organization=org,
            app=app_obj,
            defaults={"status": "ACTIVE"},
        )


def unseed(apps, schema_editor):
    App = apps.get_model("permissions", "App")
    AppSubscription = apps.get_model("billing", "AppSubscription")
    AppSubscription.objects.filter(app_id="sms").delete()
    App.objects.filter(code="sms").delete()


class Migration(migrations.Migration):
    dependencies: ClassVar[list[tuple[str, str]]] = [
        ("permissions", "0044_purchase_orders"),
        ("billing", "0003_app_foreign_key"),
        ("organizations", "0001_initial"),
    ]

    operations: ClassVar[list] = [
        migrations.RunPython(seed, unseed),
    ]
