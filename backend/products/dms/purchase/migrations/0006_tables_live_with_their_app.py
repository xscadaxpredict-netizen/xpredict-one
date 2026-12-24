"""
Vendors and purchase orders went to `shared`: nothing is left here but DMS's own screens.
(The owner, 2026-12-24.) NOTHING IS COPIED: the tables are renamed with their rows, and the rest
is Django's own record of whose model is whose. TENANT migration -- `migrate_all_tenants`.
"""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('dms_purchase', '0005_credit_days_priority'),
        ('product_accounts', '0009_tables_live_with_their_app'),
        ('product_inventory', '0007_tables_live_with_their_app'),
        ('product_procurement', '0002_tables_live_with_their_app'),
        ('shared', '0001_shared_records'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.DeleteModel(
                    name='VendorContact',
                ),
                migrations.DeleteModel(
                    name='PurchaseOrderHistory',
                ),
                migrations.DeleteModel(
                    name='PurchaseOrderItem',
                ),
                migrations.DeleteModel(
                    name='PurchaseOrderAttachment',
                ),
                migrations.DeleteModel(
                    name='PurchaseOrder',
                ),
                migrations.DeleteModel(
                    name='Vendor',
                ),
            ],
        ),
    ]
