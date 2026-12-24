"""
A QUOTATION CARRIES ITS REFERENCE AND ITS OWN OC NUMBER (the owner, 2026-11-26).
TENANT migration: production needs `migrate_all_tenants` (C69).

- `reference_no`: what the quote is for, as a number -- the enquiry's number,
  or for an AMC on a confirmed order that order's OC. Stored (the owner's
  choice), nullable; the service sets it on every save.
- `oc_number`: the quote's own order confirmation number once confirmed. ONE
  OC series for every type: a machine order and an AMC contract each take the
  next number.

BACKFILL, for what exists: every quote gets its reference; a machine quote that
is its enquiry's confirmed quote gets that order's OC number. A confirmed AMC
from before this change keeps NO number -- numbering it would need the live
series and its lock, which a migration should not take; it gets one if it is
unconfirmed and confirmed again. Production has no real customer data.
Reverse: the columns go.
"""

from django.db import migrations, models


def backfill(apps, schema_editor):
    db = schema_editor.connection.alias
    Quotation = apps.get_model("dms_sales", "Quotation")
    Enquiry = apps.get_model("dms_sales", "Enquiry")
    ConfirmedSite = apps.get_model("dms_sales", "ConfirmedSite")

    enquiries = {
        pk: (enquiry_no, confirmed_quote_id, oc_number)
        for pk, enquiry_no, confirmed_quote_id, oc_number in Enquiry._base_manager.using(db)
        .values_list("id", "enquiry_no", "confirmed_quote_id", "oc_number")
    }
    site_oc = dict(
        ConfirmedSite._base_manager.using(db).values_list("id", "oc_number")
    )

    for quote in Quotation._base_manager.using(db).only(
        "id", "enquiry_id", "site_id", "quote_type"
    ):
        enquiry_no, confirmed_quote_id, enquiry_oc = enquiries.get(quote.enquiry_id, ("", None, ""))
        reference = site_oc.get(quote.site_id) if quote.site_id else None
        reference = reference or enquiry_no or None
        own_oc = enquiry_oc or None if confirmed_quote_id == quote.id else None
        Quotation._base_manager.using(db).filter(pk=quote.pk).update(
            reference_no=reference, oc_number=own_oc
        )


class Migration(migrations.Migration):
    dependencies = [
        ("dms_sales", "0018_numbers_carry_the_territory_code"),
    ]

    operations = [
        migrations.AddField(
            model_name="quotation",
            name="reference_no",
            field=models.CharField(blank=True, max_length=50, null=True),
        ),
        migrations.AddField(
            model_name="quotation",
            name="oc_number",
            field=models.CharField(blank=True, max_length=50, null=True),
        ),
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
