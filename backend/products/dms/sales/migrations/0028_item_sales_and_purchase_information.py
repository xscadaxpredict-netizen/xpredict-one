"""
AN ITEM HAS SALES AND PURCHASE INFORMATION, as in Zoho (the owner, 2026-11-27).

- Sales information: `is_sellable` (on by default), the selling price and tax
  it already had, and `sales_description` (was `description`, renamed so
  nothing is lost; quote lines copy it).
- Purchase information: `is_purchasable` (off), `cost_price`,
  `purchase_description`.
- At least one is switched on (a database check). Every existing item is
  sellable, so every one passes.
- `product_type` (the category: Machine / Spare part / AMC plan / Service)
  and the specs table go. The store sold "Spare part" items; it sells nothing
  until E-commerce is reworked (the owner's choice). The store's shelf name
  (`category`) stays for it.

A TENANT migration: production needs `migrate_all_tenants` (C69).
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("dms_sales", "0027_items"),
    ]

    operations = [
        migrations.RenameField(
            model_name="productcatalog",
            old_name="description",
            new_name="sales_description",
        ),
        migrations.AddField(
            model_name="productcatalog",
            name="is_sellable",
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name="productcatalog",
            name="is_purchasable",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="productcatalog",
            name="cost_price",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True),
        ),
        migrations.AddField(
            model_name="productcatalog",
            name="purchase_description",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.RemoveIndex(
            model_name="productcatalog",
            name="dms_sales_p_territo_2d00ef_idx",
        ),
        migrations.RemoveField(model_name="productcatalog", name="product_type"),
        migrations.DeleteModel(name="ProductSpec"),
        migrations.AddConstraint(
            model_name="productcatalog",
            constraint=models.CheckConstraint(
                condition=models.Q(("is_sellable", True)) | models.Q(("is_purchasable", True)),
                name="item_is_sold_or_bought",
            ),
        ),
    ]
