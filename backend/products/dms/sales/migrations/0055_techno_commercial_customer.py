"""
A TECHNO-COMMERCIAL DOCUMENT IS FOR A CUSTOMER, AND MAYBE ONE OF ITS QUOTATIONS (the owner,
2026-12-24). It named only a confirmed site, and its quotation as typed words. What is saved
is linked where that is certain: the customer of its site, and the one quotation with exactly
the typed number, when it is that customer's. Nothing typed is removed.
TENANT migration -- `migrate_all_tenants`.
"""

import django.db.models.deletion
from django.db import migrations, models


def link_what_is_saved(apps, schema_editor):
    alias = schema_editor.connection.alias
    documents = apps.get_model("dms_sales", "TechnoCommercialDocument").objects.using(alias)
    quotations = apps.get_model("dms_sales", "Quotation").objects.using(alias)
    for doc in documents.select_related("site__enquiry", "quotation"):
        customer_id = doc.site.enquiry.customer_id if doc.site_id else None
        quotation = doc.quotation
        if quotation is None and doc.quote_number:
            named = list(quotations.filter(quote_no=doc.quote_number)[:2])
            if len(named) == 1 and customer_id in (None, named[0].customer_id):
                quotation = named[0]
        if quotation is not None:
            customer_id = quotation.customer_id
        if customer_id is None:
            continue
        documents.filter(pk=doc.pk).update(customer_id=customer_id, quotation=quotation)


class Migration(migrations.Migration):
    dependencies = [
        ("dms_sales", "0054_merge_items_and_amc_types_per_territory"),
    ]

    operations = [
        migrations.AddField(
            model_name="technocommercialdocument",
            name="customer",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="techno_commercial_documents",
                to="dms_sales.customer",
            ),
        ),
        migrations.RunPython(link_what_is_saved, migrations.RunPython.noop),
    ]
