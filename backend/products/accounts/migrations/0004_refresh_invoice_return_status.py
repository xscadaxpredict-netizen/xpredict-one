"""
Invoices gained a Returned tag (dms_sales 0052, the owner 2026-12-15). Work it
out once for returns already RECEIVED before it existed: Returned when every
invoiced line came back in full, Partially returned when some did.
"""

from django.db import migrations


def refresh(apps, schema_editor):
    db = schema_editor.connection.alias
    Invoice = apps.get_model("dms_sales", "Invoice")
    InvoiceItem = apps.get_model("dms_sales", "InvoiceItem")
    SalesReturnItem = apps.get_model("product_accounts", "SalesReturnItem")

    back: dict = {}
    rows = SalesReturnItem.objects.using(db).filter(
        sales_return__status="RECEIVED",
        sales_return__invoice_id__isnull=False,
        invoice_item_id__isnull=False,
    )
    for row in rows.values("sales_return__invoice_id", "invoice_item_id", "quantity"):
        per = back.setdefault(row["sales_return__invoice_id"], {})
        per[row["invoice_item_id"]] = per.get(row["invoice_item_id"], 0) + row["quantity"]
    for invoice_id, returned in back.items():
        lines = list(InvoiceItem.objects.using(db).filter(invoice_id=invoice_id))
        whole = lines and all(returned.get(line.pk, 0) >= line.quantity for line in lines)
        Invoice.objects.using(db).filter(pk=invoice_id).update(
            return_status="RETURNED" if whole else "PARTIALLY_RETURNED"
        )


class Migration(migrations.Migration):
    dependencies = [
        ("dms_sales", "0052_invoice_credits_and_return_status"),
        ("product_accounts", "0003_payments_made_expenses"),
    ]

    operations = [migrations.RunPython(refresh, migrations.RunPython.noop)]
