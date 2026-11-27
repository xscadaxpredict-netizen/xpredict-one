"""
A QUOTE'S ONLY LINK IS ITS ENQUIRY (the owner, 2026-11-27). An order
(`ConfirmedSite`) is one-to-one with its enquiry, so an ORDER_CONFIRMATION
quote's order is simply its enquiry's order: `Quotation.site` was a copy, and
the check that kept it in step with `reference_type` (`0024`) goes with it.

Before the column goes, every quote's site is checked against its enquiry: a
quote whose site belongs to ANOTHER enquiry could not be expressed any more, so
the migration stops and names it rather than lose which order it was for.

A TENANT migration: production needs `migrate_all_tenants` (C69).
"""

from django.db import migrations


def every_site_is_its_enquirys(apps, schema_editor):
    db = schema_editor.connection.alias
    Quotation = apps.get_model("dms_sales", "Quotation")
    ConfirmedSite = apps.get_model("dms_sales", "ConfirmedSite")

    enquiry_of = dict(ConfirmedSite.objects.using(db).values_list("id", "enquiry_id"))
    strays = [
        quote_no
        for quote_no, site_id, enquiry_id in Quotation.objects.using(db)
        .filter(site__isnull=False)
        .values_list("quote_no", "site_id", "enquiry_id")
        if enquiry_of.get(site_id) != enquiry_id
    ]
    if strays:
        raise RuntimeError(
            "These quotes are on an order that belongs to another enquiry: "
            + ", ".join(str(no) for no in strays)
            + ". Fix them by hand, then migrate again."
        )


class Migration(migrations.Migration):
    dependencies = [
        ("dms_sales", "0024_quote_standard_amc_and_reference"),
    ]

    operations = [
        migrations.RunPython(every_site_is_its_enquirys, migrations.RunPython.noop),
        migrations.RemoveConstraint(
            model_name="quotation",
            name="quotation_reference_matches_link",
        ),
        migrations.RemoveField(model_name="quotation", name="site"),
    ]
