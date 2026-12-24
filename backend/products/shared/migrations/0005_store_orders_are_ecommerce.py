"""
AN ORDER PLACED IN THE ONLINE STORE WAS MADE IN E-COMMERCE, not in DMS (2026-12-24).

0002 marked everything that existed `dms`, because nothing said otherwise. A store order does say:
its reference is the store's own (`receiving.STORE_REFERENCE`). Its checkout is the first step of
its history; a later step may have been done in any app, so those stay as they are. TENANT migration.
"""

from django.db import migrations

STORE_REFERENCE = "ECOMMERCE"


def say_where_they_were_placed(apps, schema_editor) -> None:
    db = schema_editor.connection.alias
    orders = apps.get_model("shared", "PurchaseOrder").objects.using(db)
    steps = apps.get_model("shared", "PurchaseOrderHistory").objects.using(db)
    placed = list(orders.filter(reference_no=STORE_REFERENCE).values_list("pk", flat=True))
    orders.filter(pk__in=placed).update(source_app="ecommerce")
    steps.filter(purchase_order_id__in=placed, from_status="").update(source_app="ecommerce")


class Migration(migrations.Migration):
    dependencies = [("shared", "0004_drop_purchase_order_files")]

    operations = [migrations.RunPython(say_where_they_were_placed, migrations.RunPython.noop)]
