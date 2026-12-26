"""
The ratings table is named procurement_...; its links follow the vendors and orders to `shared`.
(The owner, 2026-12-24.) NOTHING IS COPIED: the tables are renamed with their rows, and the rest
is Django's own record of whose model is whose. TENANT migration -- `migrate_all_tenants`.
"""

import django.db.models.deletion
from django.db import migrations, models
from shared.table_moves import renames


#: old table -> its new name
TABLES = {
    "product_procurement_vendorrating": "procurement_vendor_rating",
}
#: new table -> its indexes, which Django names after the table
INDEXES = {
    "procurement_vendor_rating": {
        "product_pro_territo_baa69b_idx": "procurement_territo_509427_idx",
    },
}

forwards, backwards = renames(TABLES, INDEXES)


class Migration(migrations.Migration):

    dependencies = [
        ('product_accounts', '0009_tables_live_with_their_app'),
        ('product_procurement', '0001_vendor_ratings'),
        ('shared', '0001_shared_records'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(forwards, backwards)],
            state_operations=[
                migrations.AlterModelTable(
                    name='VendorRating',
                    table='procurement_vendor_rating',
                ),
                migrations.RenameIndex(
                    model_name='vendorrating',
                    new_name='procurement_territo_509427_idx',
                    old_name='product_pro_territo_baa69b_idx',
                ),
                migrations.AlterField(
                    model_name='vendorrating',
                    name='vendor',
                    field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='ratings', to='shared.vendor'),
                ),
                migrations.AlterField(
                    model_name='vendorrating',
                    name='purchase_order',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='vendor_ratings', to='shared.purchaseorder'),
                ),
            ],
        ),
    ]
