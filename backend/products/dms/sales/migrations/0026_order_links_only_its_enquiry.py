"""
AN ORDER'S ONLY LINK IS ITS ENQUIRY (the owner, 2026-11-27). `ConfirmedSite`
is one-to-one with its enquiry, so its `customer` (the enquiry's customer) and
its `confirmed_quote` (the enquiry's confirmed quote, by that quote's own
status) were copies. Both go; the model reads them through the enquiry.

Before they go, every order is checked: an order whose customer is not its
enquiry's would silently change hands, so the migration stops and names it.
(Which quote won is not checked: `0023` already made the quotes say it.)

A TENANT migration: production needs `migrate_all_tenants` (C69).
"""

from django.db import migrations


def every_order_is_its_enquirys_customers(apps, schema_editor):
    db = schema_editor.connection.alias
    ConfirmedSite = apps.get_model("dms_sales", "ConfirmedSite")

    strays = [
        oc or str(site_id)
        for site_id, oc, customer_id, enquiry_customer_id in ConfirmedSite.objects.using(db)
        .values_list("id", "oc_number", "customer_id", "enquiry__customer_id")
        if customer_id != enquiry_customer_id
    ]
    if strays:
        raise RuntimeError(
            "These orders are for a different customer than their enquiry: "
            + ", ".join(strays)
            + ". Decide which is right and fix it by hand, then migrate again."
        )


class Migration(migrations.Migration):
    dependencies = [
        ("dms_sales", "0025_quote_links_only_its_enquiry"),
    ]

    operations = [
        migrations.RunPython(every_order_is_its_enquirys_customers, migrations.RunPython.noop),
        migrations.RemoveField(model_name="confirmedsite", name="customer"),
        migrations.RemoveField(model_name="confirmedsite", name="confirmed_quote"),
    ]
