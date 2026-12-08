"""
SERVICE REPORTS, AFTER ZOHO FSM (the owner, 2026-12-08), step 1: one per service
appointment, its lines and photos; signatures and photos in the PRIVATE store
(`config/private_files.py`, Q48). TENANT migration -- `migrate_all_tenants`.
"""

import django.db.models.deletion
import products.dms.site_services.models
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dms_sales', '0043_order_from_and_to'),
        ('dms_site_services', '0034_schedule_skipped_visits'),
    ]

    operations = [
        migrations.CreateModel(
            name='AppointmentReport',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('territory_id', models.UUIDField(db_index=True)),
                ('sr_no', models.CharField(max_length=50, unique=True)),
                ('findings', models.TextField(blank=True, default='')),
                ('remarks', models.TextField(blank=True, default='')),
                ('status', models.CharField(choices=[('DRAFT', 'Draft'), ('SIGNED', 'Signed')], default='DRAFT', max_length=10)),
                ('technician_signature', models.FileField(blank=True, default='', storage=products.dms.site_services.models._private_storage, upload_to=products.dms.site_services.models._report_file_path)),
                ('technician_signed_at', models.DateTimeField(blank=True, null=True)),
                ('technician_signed_by_user_id', models.UUIDField(blank=True, null=True)),
                ('customer_name', models.CharField(blank=True, default='', max_length=255)),
                ('customer_signature', models.FileField(blank=True, default='', storage=products.dms.site_services.models._private_storage, upload_to=products.dms.site_services.models._report_file_path)),
                ('customer_signed_at', models.DateTimeField(blank=True, null=True)),
                ('customer_signed_via', models.CharField(blank=True, choices=[('DEVICE', 'On the device'), ('LINK', 'By sign link')], default='', max_length=10)),
                ('sign_token', models.UUIDField(blank=True, null=True, unique=True)),
                ('sign_token_expires_at', models.DateTimeField(blank=True, null=True)),
                ('history', models.JSONField(blank=True, default=list)),
                ('appointment', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='report', to='dms_site_services.serviceappointment')),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.CreateModel(
            name='AppointmentReportItem',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('territory_id', models.UUIDField(db_index=True)),
                ('item_name', models.CharField(max_length=255)),
                ('line_type', models.CharField(choices=[('SERVICE', 'Service'), ('PART', 'Part')], max_length=10)),
                ('quantity', models.PositiveIntegerField(default=1)),
                ('description', models.CharField(blank=True, default='', max_length=500)),
                ('position', models.PositiveIntegerField(default=0)),
                ('product', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='appointment_report_items', to='dms_sales.productcatalog')),
                ('report', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='items', to='dms_site_services.appointmentreport')),
            ],
            options={
                'ordering': ['position', 'created_at'],
            },
        ),
        migrations.CreateModel(
            name='AppointmentReportPhoto',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('territory_id', models.UUIDField(db_index=True)),
                ('file', models.FileField(storage=products.dms.site_services.models._private_storage, upload_to=products.dms.site_services.models._report_file_path)),
                ('caption', models.CharField(blank=True, default='', max_length=255)),
                ('report', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='photos', to='dms_site_services.appointmentreport')),
            ],
            options={
                'ordering': ['created_at'],
            },
        ),
        migrations.AddIndex(
            model_name='appointmentreport',
            index=models.Index(fields=['territory_id', 'status'], name='dms_site_se_territo_a6bc3e_idx'),
        ),
    ]
