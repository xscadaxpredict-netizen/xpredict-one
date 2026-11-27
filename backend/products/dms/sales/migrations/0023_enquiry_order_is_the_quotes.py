"""
THE ORDER IS THE QUOTE'S, NOT A COPY ON THE ENQUIRY (the owner, 2026-11-27).
`Enquiry.confirmed_quote_id` (a bare id, never a foreign key) and
`Enquiry.oc_number` repeated what the confirmed quote and the confirmed site
already hold. The API works both out from the quote now
(`Enquiry.confirmed_quote`).

Before the columns go, every won enquiry's quote is made to say so itself, in
case an older row disagrees: the quote the enquiry named is marked CONFIRMED
(unless it is an AMC, which is never the order) and given the enquiry's OC
number if it has none. Nothing else changes.

A TENANT migration: production needs `migrate_all_tenants` (C69).
"""

from django.db import migrations


def the_quote_says_it_won(apps, schema_editor):
    db = schema_editor.connection.alias
    Enquiry = apps.get_model("dms_sales", "Enquiry")
    Quotation = apps.get_model("dms_sales", "Quotation")

    won = Enquiry.objects.using(db).filter(status="CONFIRMED").exclude(
        confirmed_quote_id__isnull=True
    )
    for enquiry in won:
        quote = (
            Quotation.objects.using(db)
            .filter(id=enquiry.confirmed_quote_id, enquiry_id=enquiry.id)
            .exclude(quote_type="AMC")
            .first()
        )
        if quote is None:
            continue
        changed = []
        if quote.status != "CONFIRMED":
            quote.status = "CONFIRMED"
            changed.append("status")
        if not quote.oc_number and enquiry.oc_number:
            quote.oc_number = enquiry.oc_number
            changed.append("oc_number")
        if changed:
            quote.save(update_fields=changed)


class Migration(migrations.Migration):
    dependencies = [
        ("dms_sales", "0022_enquiry_name_is_the_customers"),
    ]

    operations = [
        migrations.RunPython(the_quote_says_it_won, migrations.RunPython.noop),
        migrations.RemoveField(model_name="enquiry", name="confirmed_quote_id"),
        migrations.RemoveField(model_name="enquiry", name="oc_number"),
    ]
