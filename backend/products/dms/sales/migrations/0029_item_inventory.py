"""
TRACK INVENTORY FOR AN ITEM, as in Zoho (the owner, 2026-11-27) -- with no
accounts: a switch (goods only), the opening stock (fixed once set) and a
reorder point. One count per item. Every existing item starts untracked, so
the check passes for all of them.

Also: an item's unit may be blank -- required for goods, optional for a
service (the services' rule; no database change).

A TENANT migration: production needs `migrate_all_tenants` (C69).
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("dms_sales", "0028_item_sales_and_purchase_information"),
    ]

    operations = [
        migrations.AlterField(
            model_name="productcatalog",
            name="unit",
            field=models.CharField(blank=True, default="nos", max_length=20),
        ),
        migrations.AddField(
            model_name="productcatalog",
            name="track_inventory",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="productcatalog",
            name="opening_stock",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True),
        ),
        migrations.AddField(
            model_name="productcatalog",
            name="reorder_point",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True),
        ),
        migrations.AddConstraint(
            model_name="productcatalog",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(
                        track_inventory=True,
                        item_type="GOODS",
                        opening_stock__isnull=False,
                        opening_stock__gte=0,
                    )
                    | models.Q(
                        track_inventory=False,
                        opening_stock__isnull=True,
                        reorder_point__isnull=True,
                    )
                ),
                name="item_inventory_is_goods_with_opening_stock",
            ),
        ),
    ]
