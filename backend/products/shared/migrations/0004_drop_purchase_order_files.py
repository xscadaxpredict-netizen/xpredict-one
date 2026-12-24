"""The purchase orders' own file table goes: its files are in `shared_file` (0003). TENANT migration."""

from django.db import migrations

from shared.table_moves import refuse_unless_moved


class Migration(migrations.Migration):
    dependencies = [("shared", "0003_one_file_table")]

    operations = [
        migrations.RunPython(
            refuse_unless_moved("shared_purchase_order_file", "shared_file", "purchase_order_id"),
            migrations.RunPython.noop,
        ),
        migrations.DeleteModel(name="PurchaseOrderAttachment"),
    ]
