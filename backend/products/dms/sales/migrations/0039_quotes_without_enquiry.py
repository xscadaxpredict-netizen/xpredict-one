"""
A QUOTE MAY BE MADE WITHOUT AN ENQUIRY (the owner, 2026-12-02, Zoho's way).

- `Quotation.customer` (required) and `Quotation.contact` (optional): who the
  quote is for. Every existing quote has an enquiry, so both are copied from it.
- `Quotation.enquiry` becomes optional: a quote is tied to an enquiry only when
  it was made from one.
- `SalesStatusChange.enquiry` becomes optional and the history gains a
  `customer`: a quote with no enquiry hangs its history off its customer.

A TENANT migration: production needs `migrate_all_tenants` (C69).
"""

import django.db.models.deletion
from django.db import migrations, models
from django.db.models import OuterRef, Subquery


def copy_enquiry_party(apps, schema_editor):
    Quotation = apps.get_model("dms_sales", "Quotation")
    Enquiry = apps.get_model("dms_sales", "Enquiry")
    db = schema_editor.connection.alias
    enquiries = Enquiry.objects.using(db).filter(pk=OuterRef("enquiry_id"))
    Quotation.objects.using(db).update(
        customer_id=Subquery(enquiries.values("customer_id")[:1]),
        contact_id=Subquery(enquiries.values("contact_id")[:1]),
    )
    missing = Quotation.objects.using(db).filter(customer_id__isnull=True).count()
    if missing:
        raise RuntimeError(
            f"{missing} quote(s) have an enquiry with no customer; give those enquiries "
            "a customer first."
        )


class Migration(migrations.Migration):

    dependencies = [
        ("dms_sales", "0038_sales_order_payment_terms"),
    ]

    operations = [
        migrations.AddField(
            model_name="quotation",
            name="customer",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="quotations",
                to="dms_sales.customer",
            ),
        ),
        migrations.AddField(
            model_name="quotation",
            name="contact",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="quotations",
                to="dms_sales.contact",
            ),
        ),
        migrations.RunPython(copy_enquiry_party, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="quotation",
            name="customer",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="quotations",
                to="dms_sales.customer",
            ),
        ),
        migrations.AlterField(
            model_name="quotation",
            name="enquiry",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="quotations",
                to="dms_sales.enquiry",
            ),
        ),
        migrations.AlterField(
            model_name="salesstatuschange",
            name="enquiry",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="status_changes",
                to="dms_sales.enquiry",
            ),
        ),
        migrations.AddField(
            model_name="salesstatuschange",
            name="customer",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="status_changes",
                to="dms_sales.customer",
            ),
        ),
    ]
