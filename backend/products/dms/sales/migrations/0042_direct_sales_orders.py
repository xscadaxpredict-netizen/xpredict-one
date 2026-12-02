# A DIRECT SALES ORDER (the owner, 2026-12-02): `quotation` optional and a typed
# `reference_no`. A TENANT migration (`migrate_all_tenants`).

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dms_sales', '0041_line_item_name'),
    ]

    operations = [
        migrations.AddField(
            model_name='salesorder',
            name='reference_no',
            field=models.CharField(blank=True, default='', max_length=50),
        ),
        migrations.AlterField(
            model_name='salesorder',
            name='quotation',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='sales_orders', to='dms_sales.quotation'),
        ),
    ]
