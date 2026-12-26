"""
When and how a commission or lead fee was paid is its payouts' to say, not a second copy on the
quotation and the enquiry (`product_accounts/0010` kept any that had no payout). TENANT migration.
"""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("dms_sales", "0056_tables_live_with_their_app"),
        ("product_accounts", "0010_customer_files_commission"),
    ]

    operations = [
        migrations.RemoveField("quotation", "commission_payment_ref"),
        migrations.RemoveField("quotation", "commission_paid_at"),
        migrations.RemoveField("enquiry", "lead_fee_payment_ref"),
        migrations.RemoveField("enquiry", "lead_fee_paid_at"),
    ]
