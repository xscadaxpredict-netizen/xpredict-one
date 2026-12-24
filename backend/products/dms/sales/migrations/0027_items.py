"""
ITEMS (the owner, 2026-11-27): the Product Catalog becomes DMS's item list.

- `item_code` (optional; unique when given), `item_type` (Goods / Service) and
  `unit` (nos by default) on each item; SERVICE joins the categories, whose
  words become Machine / Spare part / AMC plan / Service.
- Existing AMC plans become type Service; machines and spare parts stay Goods.
  None gets a code: codes are optional, and the owner types them.
- Quote lines gain `unit`, the item's unit when the line was written.

A TENANT migration: production needs `migrate_all_tenants` (C69).
"""

from django.db import migrations, models


def amc_plans_are_services(apps, schema_editor):
    ProductCatalog = apps.get_model("dms_sales", "ProductCatalog")
    ProductCatalog.objects.using(schema_editor.connection.alias).filter(
        product_type="AMC"
    ).update(item_type="SERVICE")


class Migration(migrations.Migration):
    dependencies = [
        ("dms_sales", "0026_order_links_only_its_enquiry"),
    ]

    operations = [
        migrations.AddField(
            model_name="productcatalog",
            name="item_code",
            field=models.CharField(blank=True, max_length=40, null=True, unique=True),
        ),
        migrations.AddField(
            model_name="productcatalog",
            name="item_type",
            field=models.CharField(
                choices=[("GOODS", "Goods"), ("SERVICE", "Service")],
                default="GOODS",
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="productcatalog",
            name="unit",
            field=models.CharField(default="nos", max_length=20),
        ),
        migrations.AddField(
            model_name="quotationitem",
            name="unit",
            field=models.CharField(blank=True, default="", max_length=20),
        ),
        migrations.AlterField(
            model_name="productcatalog",
            name="product_type",
            field=models.CharField(
                choices=[
                    ("NORMAL", "Machine"),
                    ("SPARES", "Spare part"),
                    ("AMC", "AMC plan"),
                    ("SERVICE", "Service"),
                ],
                default="NORMAL",
                max_length=10,
            ),
        ),
        migrations.RunPython(amc_plans_are_services, migrations.RunPython.noop),
    ]
