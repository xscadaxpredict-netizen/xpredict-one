"""Joins the four new apps with Rahul's Geography permissions (merged 2026-12-24)."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("permissions", "0053_merge_sms_app_and_geography"),
        ("permissions", "0053_seed_hr_administration_mis_rnd_apps"),
    ]

    operations = []
