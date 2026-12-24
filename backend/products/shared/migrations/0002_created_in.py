"""
WHICH APP A SHARED RECORD WAS MADE IN (the owner, 2026-12-24; `products/shared/source.py`).

EVERYTHING THAT EXISTS IS `dms`: production has only ever run DMS (`main`), so there it is simply
true -- which is why this goes in before any other app is first deployed. TENANT migration.
"""

from django.db import migrations, models

import shared.base_models

MADE_BY_A_PERSON = (
    "customer",
    "vendor",
    "productcatalog",
    "bankaccount",
    "amcplantype",
    "salesorder",
    "purchaseorder",
    # The histories: where each step was done.
    "salesstatuschange",
    "purchaseorderhistory",
)


class Migration(migrations.Migration):
    dependencies = [
        ("shared", "0001_shared_records"),
        ("dms_sales", "0056_tables_live_with_their_app"),
    ]

    operations = [
        *(
            migrations.AddField(
                model_name=model,
                name="source_app",
                field=models.CharField(default="dms", editable=False, max_length=20),
            )
            for model in MADE_BY_A_PERSON
        ),
        # From now on the open app says it (nothing changes in the database).
        *(
            migrations.AlterField(
                model_name=model,
                name="source_app",
                field=models.CharField(
                    default=shared.base_models.app_now, editable=False, max_length=20
                ),
            )
            for model in MADE_BY_A_PERSON
        ),
        migrations.AddIndex(
            model_name="salesorder",
            index=models.Index(fields=["territory_id", "source_app", "-created_at"], name="shared_sale_territo_312cf3_idx"),
        ),
        migrations.AddIndex(
            model_name="purchaseorder",
            index=models.Index(fields=["territory_id", "source_app", "-po_date"], name="shared_purc_territo_8edd8a_idx"),
        ),
    ]
