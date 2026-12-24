"""
QUOTE VALIDITY (the owner, 2026-11-30): a quote's term (Net 15 / 30 / 45 / 90),
the day it was sent and its last valid day. "Expired" is worked out from the
last valid day, never stored.

Quotes already past Draft get Net 30 counted from the day they were made --
exactly what their printed quotes have always said ("Valid Till" = date + 30
days). Drafts get neither date; theirs come when they are sent.

A TENANT migration: production runs `migrate_all_tenants`.
"""

import datetime
from zoneinfo import ZoneInfo

from django.db import migrations, models

_INDIA = ZoneInfo("Asia/Kolkata")


def stamp(apps, schema_editor):
    db = schema_editor.connection.alias
    Quotation = apps.get_model("dms_sales", "Quotation")
    for quote in Quotation.objects.using(db).exclude(status="DRAFT").only("id", "created_at"):
        sent_on = quote.created_at.astimezone(_INDIA).date()
        Quotation.objects.using(db).filter(id=quote.id).update(
            sent_on=sent_on, valid_until=sent_on + datetime.timedelta(days=30)
        )


def unstamp(apps, schema_editor):
    db = schema_editor.connection.alias
    apps.get_model("dms_sales", "Quotation").objects.using(db).update(valid_until=None)


class Migration(migrations.Migration):

    dependencies = [
        ('dms_sales', '0033_quotation_revisions'),
    ]

    operations = [
        migrations.AddField(
            model_name='quotation',
            name='sent_on',
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='quotation',
            name='validity_days',
            field=models.PositiveSmallIntegerField(choices=[(15, 'Net 15'), (30, 'Net 30'), (45, 'Net 45'), (90, 'Net 90')], default=30),
        ),
        migrations.RunPython(stamp, unstamp),
    ]
