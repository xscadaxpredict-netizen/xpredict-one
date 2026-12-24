"""Joins the move to SMS with Rahul's shared AMC types (merged 2026-12-24)."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("sms_services", "0039_rename_indexes_for_sms"),
        ("sms_services", "0039_sales_records_find_their_amc_type"),
    ]

    operations = []
