"""
A SALES ORDER KEEPS ITS OWN "FROM" AND A QUOTE'S FULL "TO" (the owner,
2026-12-02: the order page laid out as a quote's From / To): who sells
(company, address, phone, email, state, GSTIN, PAN) and the customer's PAN and
place of supply. Orders made from a quote take them from it. A TENANT
migration (`migrate_all_tenants`).
"""

from django.db import migrations, models
from django.db.models import OuterRef, Subquery

COPIED = {
    "from_company_name": "from_company_name",
    "from_address": "from_address",
    "from_phone": "from_phone",
    "from_email": "from_email",
    "from_state": "from_state",
    "from_gst": "from_gst",
    "from_pan": "from_pan",
    "pan": "to_pan",
    "place_of_supply": "to_state",
}


def copy_from_quotes(apps, schema_editor):
    db = schema_editor.connection.alias
    Quotation = apps.get_model("dms_sales", "Quotation")
    SalesOrder = apps.get_model("dms_sales", "SalesOrder")
    quote = Quotation.objects.using(db).filter(pk=OuterRef("quotation_id"))
    SalesOrder.objects.using(db).filter(quotation_id__isnull=False).update(
        **{field: Subquery(quote.values(source)[:1]) for field, source in COPIED.items()}
    )


class Migration(migrations.Migration):

    dependencies = [
        ('dms_sales', '0042_direct_sales_orders'),
    ]

    operations = [
        migrations.AddField(
            model_name='salesorder',
            name='from_address',
            field=models.TextField(blank=True, default=''),
        ),
        migrations.AddField(
            model_name='salesorder',
            name='from_company_name',
            field=models.CharField(blank=True, default='', max_length=255),
        ),
        migrations.AddField(
            model_name='salesorder',
            name='from_email',
            field=models.EmailField(blank=True, default='', max_length=254),
        ),
        migrations.AddField(
            model_name='salesorder',
            name='from_gst',
            field=models.CharField(blank=True, default='', max_length=20),
        ),
        migrations.AddField(
            model_name='salesorder',
            name='from_pan',
            field=models.CharField(blank=True, default='', max_length=15),
        ),
        migrations.AddField(
            model_name='salesorder',
            name='from_phone',
            field=models.CharField(blank=True, default='', max_length=20),
        ),
        migrations.AddField(
            model_name='salesorder',
            name='from_state',
            field=models.CharField(blank=True, default='', max_length=100),
        ),
        migrations.AddField(
            model_name='salesorder',
            name='pan',
            field=models.CharField(blank=True, default='', max_length=15),
        ),
        migrations.AddField(
            model_name='salesorder',
            name='place_of_supply',
            field=models.CharField(blank=True, default='', max_length=100),
        ),
        migrations.RunPython(copy_from_quotes, migrations.RunPython.noop),
    ]
