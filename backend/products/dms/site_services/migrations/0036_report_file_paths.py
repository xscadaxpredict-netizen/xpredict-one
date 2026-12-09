"""
SERVICE REPORTS: a file's stored path may be 255 characters, not Django's 100 --
an organisation with a long name could not store a signature (found in the
browser, 2026-12-08). TENANT migration -- `migrate_all_tenants`.
"""

import products.dms.site_services.models
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dms_site_services', '0035_service_reports'),
    ]

    operations = [
        migrations.AlterField(
            model_name='appointmentreport',
            name='customer_signature',
            field=models.FileField(blank=True, default='', max_length=255, storage=products.dms.site_services.models._private_storage, upload_to=products.dms.site_services.models._report_file_path),
        ),
        migrations.AlterField(
            model_name='appointmentreport',
            name='technician_signature',
            field=models.FileField(blank=True, default='', max_length=255, storage=products.dms.site_services.models._private_storage, upload_to=products.dms.site_services.models._report_file_path),
        ),
        migrations.AlterField(
            model_name='appointmentreportphoto',
            name='file',
            field=models.FileField(max_length=255, storage=products.dms.site_services.models._private_storage, upload_to=products.dms.site_services.models._report_file_path),
        ),
    ]
