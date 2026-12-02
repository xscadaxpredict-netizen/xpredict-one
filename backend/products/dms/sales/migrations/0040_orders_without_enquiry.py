"""
A SALES ORDER MAY HAVE NO ENQUIRY (the owner, 2026-12-02, step B): one made
from a quote with no enquiry.

- `SalesOrder.customer` (required): who the order is for. Every existing order
  has an enquiry, so it is copied from it.
- `SalesOrder.enquiry` becomes optional.
- "A confirmed order has its site" now holds for orders of an enquiry only: a
  standard order with no enquiry makes no site.

A TENANT migration: production needs `migrate_all_tenants` (C69).
"""

import django.db.models.deletion
from django.db import migrations, models
from django.db.models import OuterRef, Subquery


def copy_enquiry_customer(apps, schema_editor):
    SalesOrder = apps.get_model("dms_sales", "SalesOrder")
    Enquiry = apps.get_model("dms_sales", "Enquiry")
    db = schema_editor.connection.alias
    enquiries = Enquiry.objects.using(db).filter(pk=OuterRef("enquiry_id"))
    SalesOrder.objects.using(db).update(
        customer_id=Subquery(enquiries.values("customer_id")[:1])
    )
    missing = SalesOrder.objects.using(db).filter(customer_id__isnull=True).count()
    if missing:
        raise RuntimeError(
            f"{missing} sales order(s) have an enquiry with no customer; give those enquiries "
            "a customer first."
        )


class Migration(migrations.Migration):

    dependencies = [
        ("dms_sales", "0039_quotes_without_enquiry"),
    ]

    operations = [
        migrations.AddField(
            model_name="salesorder",
            name="customer",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="sales_orders",
                to="dms_sales.customer",
            ),
        ),
        migrations.RunPython(copy_enquiry_customer, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="salesorder",
            name="customer",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="sales_orders",
                to="dms_sales.customer",
            ),
        ),
        migrations.AlterField(
            model_name="salesorder",
            name="enquiry",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="sales_orders",
                to="dms_sales.enquiry",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="salesorder",
            name="sales_order_confirmed_has_site",
        ),
        migrations.AddConstraint(
            model_name="salesorder",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("status", "CONFIRMED"), _negated=True)
                    | models.Q(("site__isnull", False))
                    | models.Q(("enquiry__isnull", True))
                ),
                name="sales_order_confirmed_has_site",
            ),
        ),
    ]
