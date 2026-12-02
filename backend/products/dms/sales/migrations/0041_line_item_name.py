"""
A LINE NAMES ITS ITEM; THE DESCRIPTION IS OPTIONAL (the owner, 2026-12-02).

Quote and sales order lines gain `item_name` (the item's name as the line was
written, set by the server); `description` may be blank. Existing lines that
pick an item take its current name. A TENANT migration (`migrate_all_tenants`).
"""

from django.db import migrations, models
from django.db.models import OuterRef, Subquery


def name_the_items(apps, schema_editor):
    db = schema_editor.connection.alias
    product = apps.get_model("dms_sales", "ProductCatalog")
    names = product.objects.using(db).filter(pk=OuterRef("product_id")).values("name")[:1]
    for model in ("QuotationItem", "SalesOrderItem"):
        lines = apps.get_model("dms_sales", model)
        lines.objects.using(db).filter(product_id__isnull=False).update(item_name=Subquery(names))


class Migration(migrations.Migration):

    dependencies = [
        ('dms_sales', '0040_orders_without_enquiry'),
    ]

    operations = [
        migrations.AddField(
            model_name='quotationitem',
            name='item_name',
            field=models.CharField(blank=True, default='', max_length=255),
        ),
        migrations.AddField(
            model_name='salesorderitem',
            name='item_name',
            field=models.CharField(blank=True, default='', max_length=255),
        ),
        migrations.AlterField(
            model_name='quotationitem',
            name='description',
            field=models.CharField(blank=True, default='', max_length=500),
        ),
        migrations.AlterField(
            model_name='salesorderitem',
            name='description',
            field=models.CharField(blank=True, default='', max_length=500),
        ),
        migrations.RunPython(name_the_items, migrations.RunPython.noop),
    ]
