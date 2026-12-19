"""
Q123 (the owner, 2026-12-19): an AMC quotation or sales order names one of the
ORGANISATION'S OWN AMC types, no longer a fixed Comprehensive /
Non-Comprehensive. `amc_type` becomes the type's NAME as the record was saved;
`amc_type_id` says which type it is.

This one turns the two old codes into their words. `dms_site_services/0039`
then finds each record's type by that name -- there, not here, because the types
are that module's and it already depends on this one.

TENANT migration: `migrate_all_tenants` in production. The reverse puts the
codes back, where the name is still one of the two.
"""

from django.db import migrations, models

WORDS = {"COMPREHENSIVE": "Comprehensive", "NON_COMPREHENSIVE": "Non-Comprehensive"}


def _rewrite(apps, schema_editor, pairs):
    for name in ("Quotation", "SalesOrder"):
        rows = apps.get_model("dms_sales", name).objects.using(schema_editor.connection.alias)
        for old, new in pairs:
            rows.filter(amc_type=old).update(amc_type=new)


def codes_to_words(apps, schema_editor):
    _rewrite(apps, schema_editor, WORDS.items())


def words_to_codes(apps, schema_editor):
    _rewrite(apps, schema_editor, [(word, code) for code, word in WORDS.items()])


class Migration(migrations.Migration):

    dependencies = [
        ("dms_sales", "0052_item_shared"),
    ]

    operations = [
        migrations.AlterField(
            model_name="quotation",
            name="amc_type",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.AlterField(
            model_name="salesorder",
            name="amc_type",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.AddField(
            model_name="quotation",
            name="amc_type_id",
            field=models.UUIDField(blank=True, db_index=True, null=True),
        ),
        migrations.AddField(
            model_name="salesorder",
            name="amc_type_id",
            field=models.UUIDField(blank=True, db_index=True, null=True),
        ),
        migrations.RunPython(codes_to_words, words_to_codes),
    ]
