"""The receives' own file table goes: its files are in `shared_file` (shared 0003). TENANT migration."""

from django.db import migrations

from shared.table_moves import refuse_unless_moved


class Migration(migrations.Migration):
    dependencies = [
        ("product_inventory", "0007_tables_live_with_their_app"),
        ("shared", "0003_one_file_table"),
    ]

    operations = [
        migrations.RunPython(
            refuse_unless_moved("inventory_receive_file", "shared_file", "goods_receive_id"),
            migrations.RunPython.noop,
        ),
        migrations.DeleteModel(name="GoodsReceiveAttachment"),
    ]
