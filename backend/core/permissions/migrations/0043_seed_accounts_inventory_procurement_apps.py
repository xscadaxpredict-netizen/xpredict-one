"""
Seed Accounts, Inventory, and Procurement apps and activate them (along with
E-commerce) for existing organizations so their UI skeletons can be opened
from the launcher.
"""

from __future__ import annotations

from typing import ClassVar

from django.db import migrations

NEW_APPS = [
    # code, name, unit_aware, display_order
    ("accounts", "Accounts", False, 4),
    ("inventory", "Inventory", False, 5),
    ("procurement", "Procurement", False, 6),
]


def seed(apps, schema_editor):
    App = apps.get_model("permissions", "App")
    Organization = apps.get_model("organizations", "Organization")
    AppSubscription = apps.get_model("billing", "AppSubscription")

    for code, name, unit_aware, display_order in NEW_APPS:
        App.objects.update_or_create(
            code=code,
            defaults={"name": name, "unit_aware": unit_aware, "display_order": display_order},
        )

    for org in Organization.objects.all():
        for code in ["accounts", "inventory", "procurement", "ecommerce"]:
            app_obj = App.objects.filter(code=code).first()
            if app_obj:
                AppSubscription.objects.update_or_create(
                    organization=org,
                    app=app_obj,
                    defaults={"status": "ACTIVE"},
                )


def unseed(apps, schema_editor):
    App = apps.get_model("permissions", "App")
    AppSubscription = apps.get_model("billing", "AppSubscription")
    codes = [code for code, *_ in NEW_APPS]
    AppSubscription.objects.filter(app_id__in=codes).delete()
    App.objects.filter(code__in=codes).delete()


class Migration(migrations.Migration):
    dependencies: ClassVar[list[tuple[str, str]]] = [
        ("permissions", "0042_merge_0035_invoices_0041_services_service_reports"),
        ("billing", "0003_app_foreign_key"),
        ("organizations", "0001_initial"),
    ]

    operations: ClassVar[list] = [
        migrations.RunPython(seed, unseed),
    ]
