"""Joins the SMS app with Rahul's Geography permissions (merged 2026-12-24)."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("permissions", "0052_merge_sms_app_and_role_territory"),
        ("permissions", "0052_admin_geography"),
    ]

    operations = []
