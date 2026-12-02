"""
THE CUSTOMER (the owner, 2026-12-01): an asset or a request that named a contact
alone now names that contact's customer (made for it by `dms_sales/0037`), and
the customer becomes required on both. ONE-WAY, like `dms_sales/0037`.
"""

from django.db import migrations, models
import django.db.models.deletion


def fill_customers(apps, schema_editor):
    db = schema_editor.connection.alias
    for model_name in ("Asset", "ServiceRequest"):
        model = apps.get_model("dms_site_services", model_name)
        for row in model.objects.using(db).filter(customer__isnull=True, contact__isnull=False):
            row.customer_id = row.contact.customer_id
            row.save(update_fields=["customer"])
        left = model.objects.using(db).filter(customer__isnull=True).count()
        if left:
            raise RuntimeError(f"{left} {model_name} rows name neither a customer nor a contact.")


class Migration(migrations.Migration):
    dependencies = [
        ("dms_sales", "0037_customers_and_contact_persons"),
        ("dms_site_services", "0019_asset_request_customer_fk"),
    ]

    operations = [
        migrations.RunPython(fill_customers, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="asset",
            name="customer",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="assets",
                to="dms_sales.customer",
            ),
        ),
        migrations.AlterField(
            model_name="servicerequest",
            name="customer",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="service_requests",
                to="dms_sales.customer",
            ),
        ),
    ]
