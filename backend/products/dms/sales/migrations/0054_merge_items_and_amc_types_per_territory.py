"""Joins invoice credits with Rahul's items and AMC types per territory (merged 2026-12-24)."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("dms_sales", "0053_invoice_enquiry_needs_order"),
        ("dms_sales", "0053_amc_type_of_the_organisation"),
    ]

    operations = []
