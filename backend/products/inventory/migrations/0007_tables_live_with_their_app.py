"""
Packages come from DMS Sales; every Inventory table is named inventory_...
(The owner, 2026-12-24.) NOTHING IS COPIED: the tables are renamed with their rows, and the rest
is Django's own record of whose model is whose. TENANT migration -- `migrate_all_tenants`.
"""

import django.db.models.deletion
import django.utils.timezone
import uuid
from django.db import migrations, models
from shared.table_moves import renames


#: old table -> its new name
TABLES = {
    "product_inventory_stockbalance": "inventory_stock_balance",
    "product_inventory_stockmovement": "inventory_stock_movement",
    "product_inventory_adjustmentreason": "inventory_adjustment_reason",
    "product_inventory_stockadjustment": "inventory_adjustment",
    "product_inventory_stockadjustmentline": "inventory_adjustment_line",
    "product_inventory_goodsreceive": "inventory_receive",
    "product_inventory_goodsreceiveline": "inventory_receive_line",
    "product_inventory_goodsreceiveattachment": "inventory_receive_file",
    "dms_sales_package": "inventory_package",
    "dms_sales_packageitem": "inventory_package_line",
    "product_inventory_shipment": "inventory_shipment",
}
#: new table -> its indexes, which Django names after the table
INDEXES = {
    "inventory_stock_movement": {
        "product_inv_item_id_ab68e2_idx": "inventory_s_item_id_c44f4d_idx",
        "product_inv_source__349dd0_idx": "inventory_s_source__bad4ed_idx",
    },
    "inventory_adjustment": {
        "product_inv_adjustm_0c4d93_idx": "inventory_a_adjustm_dcf6dc_idx",
    },
    "inventory_receive": {
        "product_inv_territo_43caec_idx": "inventory_r_territo_7cee27_idx",
    },
    "inventory_package": {
        "dms_sales_p_territo_43a47f_idx": "inventory_p_territo_770175_idx",
        "dms_sales_p_territo_9541a2_idx": "inventory_p_territo_2dfbbb_idx",
    },
    "inventory_package_line": {
        "dms_sales_p_territo_e86915_idx": "inventory_p_territo_925fcc_idx",
        "dms_sales_p_territo_0bd4db_idx": "inventory_p_territo_201952_idx",
    },
    "inventory_shipment": {
        "product_inv_territo_7d89fc_idx": "inventory_s_territo_a6aab5_idx",
    },
}

forwards, backwards = renames(TABLES, INDEXES)


class Migration(migrations.Migration):

    dependencies = [
        ('product_accounts', '0009_tables_live_with_their_app'),
        ('product_inventory', '0006_adjustment_edited_at'),
        ('shared', '0001_shared_records'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(forwards, backwards)],
            state_operations=[
                migrations.AlterModelTable(
                    name='StockBalance',
                    table='inventory_stock_balance',
                ),
                migrations.AlterModelTable(
                    name='StockMovement',
                    table='inventory_stock_movement',
                ),
                migrations.RenameIndex(
                    model_name='stockmovement',
                    new_name='inventory_s_item_id_c44f4d_idx',
                    old_name='product_inv_item_id_ab68e2_idx',
                ),
                migrations.RenameIndex(
                    model_name='stockmovement',
                    new_name='inventory_s_source__bad4ed_idx',
                    old_name='product_inv_source__349dd0_idx',
                ),
                migrations.AlterModelTable(
                    name='AdjustmentReason',
                    table='inventory_adjustment_reason',
                ),
                migrations.AlterModelTable(
                    name='StockAdjustment',
                    table='inventory_adjustment',
                ),
                migrations.RenameIndex(
                    model_name='stockadjustment',
                    new_name='inventory_a_adjustm_dcf6dc_idx',
                    old_name='product_inv_adjustm_0c4d93_idx',
                ),
                migrations.AlterModelTable(
                    name='StockAdjustmentLine',
                    table='inventory_adjustment_line',
                ),
                migrations.AlterModelTable(
                    name='GoodsReceive',
                    table='inventory_receive',
                ),
                migrations.RenameIndex(
                    model_name='goodsreceive',
                    new_name='inventory_r_territo_7cee27_idx',
                    old_name='product_inv_territo_43caec_idx',
                ),
                migrations.AlterModelTable(
                    name='GoodsReceiveLine',
                    table='inventory_receive_line',
                ),
                migrations.AlterModelTable(
                    name='GoodsReceiveAttachment',
                    table='inventory_receive_file',
                ),
                migrations.CreateModel(
                    name='Package',
                    fields=[
                        ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                        ('updated_at', models.DateTimeField(auto_now=True)),
                        ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                        ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                        ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                        ('territory_id', models.UUIDField(db_index=True)),
                        ('sales_order', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='packages', to='shared.salesorder')),
                        ('customer', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='packages', to='shared.customer')),
                        ('package_no', models.CharField(max_length=32)),
                        ('status', models.CharField(choices=[('PACKED', 'Packed'), ('VOID', 'Void')], default='PACKED', max_length=20)),
                        ('package_date', models.DateField(default=django.utils.timezone.localdate)),
                        ('shipping_address', models.TextField(blank=True, default='')),
                        ('notes', models.TextField(blank=True, default='')),
                        ('packed_at', models.DateTimeField(blank=True, null=True)),
                        ('voided_at', models.DateTimeField(blank=True, null=True)),
                        ('void_reason', models.TextField(blank=True, default='')),
                    ],
                    options={
                        'db_table': 'inventory_package',
                        'indexes': [models.Index(fields=['territory_id', 'status'], name='inventory_p_territo_2dfbbb_idx'), models.Index(fields=['territory_id', '-package_date', '-created_at'], name='inventory_p_territo_770175_idx')],
                        'constraints': [models.UniqueConstraint(fields=('package_no',), name='uq_package_no')],
                    },
                ),
                migrations.CreateModel(
                    name='PackageItem',
                    fields=[
                        ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                        ('updated_at', models.DateTimeField(auto_now=True)),
                        ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                        ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                        ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                        ('territory_id', models.UUIDField(db_index=True)),
                        ('package', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='items', to='product_inventory.package')),
                        ('order_item', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='package_items', to='shared.salesorderitem')),
                        ('description', models.CharField(max_length=500)),
                        ('hsn_code', models.CharField(blank=True, default='', max_length=20)),
                        ('unit', models.CharField(blank=True, default='', max_length=20)),
                        ('quantity', models.PositiveIntegerField()),
                    ],
                    options={
                        'db_table': 'inventory_package_line',
                        'ordering': ['created_at'],
                        'indexes': [models.Index(fields=['territory_id', 'package_id'], name='inventory_p_territo_201952_idx'), models.Index(fields=['territory_id', 'order_item_id'], name='inventory_p_territo_925fcc_idx')],
                        'constraints': [models.UniqueConstraint(fields=('package', 'order_item'), name='uq_package_item_package_order_item'), models.CheckConstraint(condition=models.Q(('quantity__gt', 0)), name='package_item_quantity_positive')],
                    },
                ),
                migrations.AlterModelTable(
                    name='Shipment',
                    table='inventory_shipment',
                ),
                migrations.RenameIndex(
                    model_name='shipment',
                    new_name='inventory_s_territo_a6aab5_idx',
                    old_name='product_inv_territo_7d89fc_idx',
                ),
                migrations.AlterField(
                    model_name='stockbalance',
                    name='item',
                    field=models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='stock_balance', to='shared.productcatalog'),
                ),
                migrations.AlterField(
                    model_name='stockmovement',
                    name='item',
                    field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='stock_movements', to='shared.productcatalog'),
                ),
                migrations.AlterField(
                    model_name='stockadjustmentline',
                    name='item',
                    field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='stock_adjustment_lines', to='shared.productcatalog'),
                ),
                migrations.AlterField(
                    model_name='goodsreceive',
                    name='purchase_order',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='goods_receives', to='shared.purchaseorder'),
                ),
                migrations.AlterField(
                    model_name='goodsreceive',
                    name='vendor',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='goods_receives', to='shared.vendor'),
                ),
                migrations.AlterField(
                    model_name='goodsreceiveline',
                    name='purchase_order_item',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='receive_lines', to='shared.purchaseorderitem'),
                ),
                migrations.AlterField(
                    model_name='goodsreceiveline',
                    name='item',
                    field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='receive_lines', to='shared.productcatalog'),
                ),
                migrations.AlterField(
                    model_name='shipment',
                    name='package',
                    field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='shipments', to='product_inventory.package'),
                ),
            ],
        ),
    ]
