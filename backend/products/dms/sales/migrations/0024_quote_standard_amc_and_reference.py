"""
QUOTES ARE STANDARD OR AMC, AND SAY WHAT THEY ARE FOR (the owner, 2026-11-27).

1. `Quotation.reference_type` is added: ENQUIRY or ORDER_CONFIRMATION. There is
   no third value -- every quote is for an enquiry or a confirmed order.
2. Existing quotes are brought in line:
   - NORMAL and SPARES quotes become STANDARD (old SPR/ numbers are kept);
   - a quote on an order (`site` set) is ORDER_CONFIRMATION, every other
     ENQUIRY;
   - a quote with no enquiry (none should exist: the only way to make one is
     through an enquiry) stops the migration, naming it, rather than being
     guessed at.
3. `quote_type` takes its new choices (STANDARD default).
4. `enquiry` becomes required and both links PROTECT what they point at (they
   were SET_NULL, which could leave a quote pointing at nothing).
5. A database check holds `reference_type` and `site` together.

A TENANT migration: production needs `migrate_all_tenants` (C69).
"""

import django.db.models.deletion
from django.db import migrations, models


def bring_quotes_in_line(apps, schema_editor):
    db = schema_editor.connection.alias
    Quotation = apps.get_model("dms_sales", "Quotation")

    orphans = list(
        Quotation.objects.using(db).filter(enquiry__isnull=True).values_list("quote_no", flat=True)
    )
    if orphans:
        raise RuntimeError(
            "These quotes have no enquiry, so what they are for is unknown: "
            + ", ".join(str(no) for no in orphans)
            + ". Link or delete them, then migrate again."
        )

    quotes = Quotation.objects.using(db)
    quotes.filter(quote_type__in=["NORMAL", "SPARES"]).update(quote_type="STANDARD")
    quotes.filter(site__isnull=False).update(reference_type="ORDER_CONFIRMATION")
    quotes.filter(site__isnull=True).update(reference_type="ENQUIRY")


class Migration(migrations.Migration):
    dependencies = [
        ("dms_sales", "0023_enquiry_order_is_the_quotes"),
    ]

    operations = [
        migrations.AddField(
            model_name="quotation",
            name="reference_type",
            field=models.CharField(
                choices=[("ENQUIRY", "Enquiry"), ("ORDER_CONFIRMATION", "Order confirmation")],
                default="ENQUIRY",
                max_length=20,
            ),
        ),
        migrations.RunPython(bring_quotes_in_line, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="quotation",
            name="quote_type",
            field=models.CharField(
                choices=[("STANDARD", "Standard"), ("AMC", "AMC")],
                default="STANDARD",
                max_length=10,
            ),
        ),
        migrations.AlterField(
            model_name="quotation",
            name="enquiry",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="quotations",
                to="dms_sales.enquiry",
            ),
        ),
        migrations.AlterField(
            model_name="quotation",
            name="site",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="quotations",
                to="dms_sales.confirmedsite",
            ),
        ),
        migrations.AddConstraint(
            model_name="quotation",
            constraint=models.CheckConstraint(
                condition=models.Q(("reference_type", "ENQUIRY"), ("site__isnull", True))
                | models.Q(("reference_type", "ORDER_CONFIRMATION"), ("site__isnull", False)),
                name="quotation_reference_matches_link",
            ),
        ),
    ]
