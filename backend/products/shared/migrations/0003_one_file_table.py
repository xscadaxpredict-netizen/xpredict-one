"""
ONE TABLE FOR THE FILES KEPT WITH RECORDS (the owner, 2026-12-24). Six tables had the same four
columns; every file moves here with its id, its record, its dates and who added it. The files
themselves stay in the folders they are in. The six tables are dropped by their own apps' next
migrations, which count again first. TENANT migration.
"""

import uuid

import django.db.models.deletion
from django.db import migrations, models

import products.shared.models.files

#: old table -> (its link's column, the link here)
FROM = {
    "shared_purchase_order_file": ("purchase_order_id", "purchase_order_id"),
    "accounts_bill_file": ("bill_id", "bill_id"),
    "accounts_payment_made_file": ("payment_id", "payment_made_id"),
    "accounts_payment_received_file": ("payment_id", "payment_received_id"),
    "accounts_commission_payout_file": ("payout_id", "commission_payout_id"),
    "inventory_receive_file": ("receive_id", "goods_receive_id"),
}
SAME = (
    "id, created_at, updated_at, created_by_user_id, updated_by_user_id, territory_id, "
    "file, file_name, file_size, mime_type"
)


def bring_the_files(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        for table, (theirs, ours) in FROM.items():
            cursor.execute(
                f"INSERT INTO shared_file ({SAME}, {ours}) SELECT {SAME}, {theirs} FROM {table}"
            )


def take_them_back(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("DELETE FROM shared_file")


class Migration(migrations.Migration):
    dependencies = [
        ("shared", "0002_created_in"),
        ("product_accounts", "0009_tables_live_with_their_app"),
        ("product_inventory", "0007_tables_live_with_their_app"),
    ]

    operations = [
        migrations.CreateModel(
            name='RecordFile',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('territory_id', models.UUIDField(db_index=True)),
                ('purchase_order', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='attachments', to='shared.purchaseorder')),
                ('bill', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='attachments', to='product_accounts.bill')),
                ('payment_made', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='attachments', to='product_accounts.paymentmade')),
                ('payment_received', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='attachments', to='product_accounts.paymentreceived')),
                ('commission_payout', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='attachments', to='product_accounts.agentpayout')),
                ('goods_receive', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='attachments', to='product_inventory.goodsreceive')),
                ('file', models.FileField(upload_to=products.shared.models.files.file_folder)),
                ('file_name', models.CharField(blank=True, default='', max_length=255)),
                ('file_size', models.PositiveIntegerField(default=0)),
                ('mime_type', models.CharField(blank=True, default='', max_length=100)),
            ],
            options={
                'db_table': 'shared_file',
                'ordering': ['created_at'],
                'constraints': [models.CheckConstraint(condition=models.Q(models.Q(('bill__isnull', True), ('commission_payout__isnull', True), ('goods_receive__isnull', True), ('payment_made__isnull', True), ('payment_received__isnull', True), ('purchase_order__isnull', False)), models.Q(('bill__isnull', False), ('commission_payout__isnull', True), ('goods_receive__isnull', True), ('payment_made__isnull', True), ('payment_received__isnull', True), ('purchase_order__isnull', True)), models.Q(('bill__isnull', True), ('commission_payout__isnull', True), ('goods_receive__isnull', True), ('payment_made__isnull', False), ('payment_received__isnull', True), ('purchase_order__isnull', True)), models.Q(('bill__isnull', True), ('commission_payout__isnull', True), ('goods_receive__isnull', True), ('payment_made__isnull', True), ('payment_received__isnull', False), ('purchase_order__isnull', True)), models.Q(('bill__isnull', True), ('commission_payout__isnull', False), ('goods_receive__isnull', True), ('payment_made__isnull', True), ('payment_received__isnull', True), ('purchase_order__isnull', True)), models.Q(('bill__isnull', True), ('commission_payout__isnull', True), ('goods_receive__isnull', False), ('payment_made__isnull', True), ('payment_received__isnull', True), ('purchase_order__isnull', True)), _connector='OR'), name='file_of_one_record')],
                'indexes': [],
            },
        ),
        migrations.RunPython(bring_the_files, take_them_back),
    ]
