# WORK ORDERS (the owner, 2026-12-02): the job, its assets and its services & parts.
# A TENANT migration (`migrate_all_tenants`).

import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dms_sales', '0043_order_from_and_to'),
        ('dms_site_services', '0020_asset_request_customer_required'),
    ]

    operations = [
        migrations.CreateModel(
            name='WorkOrder',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('territory_id', models.UUIDField(db_index=True)),
                ('wo_no', models.CharField(max_length=50, unique=True)),
                ('summary', models.CharField(max_length=255)),
                ('description', models.TextField(blank=True, default='')),
                ('work_type', models.CharField(choices=[('BREAKDOWN', 'Breakdown'), ('INSTALLATION', 'Installation'), ('GENERAL_SERVICE', 'General service'), ('OTHER', 'Other')], default='BREAKDOWN', max_length=20)),
                ('priority', models.CharField(choices=[('LOW', 'Low'), ('MEDIUM', 'Medium'), ('HIGH', 'High'), ('CRITICAL', 'Critical')], default='MEDIUM', max_length=10)),
                ('street1', models.CharField(blank=True, default='', max_length=255)),
                ('street2', models.CharField(blank=True, default='', max_length=255)),
                ('city', models.CharField(blank=True, default='', max_length=100)),
                ('state', models.CharField(blank=True, default='', max_length=100)),
                ('zip_code', models.CharField(blank=True, default='', max_length=20)),
                ('country', models.CharField(blank=True, default='', max_length=100)),
                ('due_date', models.DateField(blank=True, null=True)),
                ('preferred_date', models.DateField(blank=True, null=True)),
                ('preferred_time', models.CharField(choices=[('ANY', 'Any time'), ('MORNING', 'Morning'), ('AFTERNOON', 'Afternoon'), ('EVENING', 'Evening')], default='ANY', max_length=10)),
                ('status', models.CharField(choices=[('NEW', 'New'), ('IN_PROGRESS', 'In Progress'), ('COMPLETED', 'Completed'), ('CANCELLED', 'Cancelled')], default='NEW', max_length=12)),
                ('completed_at', models.DateTimeField(blank=True, null=True)),
                ('cancelled_at', models.DateTimeField(blank=True, null=True)),
                ('cancel_reason', models.TextField(blank=True, default='')),
                ('history', models.JSONField(blank=True, default=list)),
                ('contact', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='work_orders', to='dms_sales.contact')),
                ('customer', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='work_orders', to='dms_sales.customer')),
                ('request', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='work_orders', to='dms_site_services.servicerequest')),
            ],
        ),
        migrations.CreateModel(
            name='WorkOrderAsset',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('territory_id', models.UUIDField(db_index=True)),
                ('asset', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='work_order_links', to='dms_site_services.asset')),
                ('work_order', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='work_order_assets', to='dms_site_services.workorder')),
            ],
            options={
                'ordering': ['created_at'],
            },
        ),
        migrations.CreateModel(
            name='WorkOrderItem',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('territory_id', models.UUIDField(db_index=True)),
                ('item_name', models.CharField(blank=True, default='', max_length=255)),
                ('description', models.CharField(blank=True, default='', max_length=500)),
                ('hsn_code', models.CharField(blank=True, default='', max_length=20)),
                ('unit', models.CharField(blank=True, default='', max_length=20)),
                ('locked_base_price', models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ('locked_margin', models.DecimalField(decimal_places=2, default=0, max_digits=5)),
                ('locked_gst_rate', models.DecimalField(decimal_places=2, default=18, max_digits=5)),
                ('quantity', models.PositiveIntegerField(default=1)),
                ('product', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='work_order_items', to='dms_sales.productcatalog')),
                ('work_order', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='items', to='dms_site_services.workorder')),
            ],
            options={
                'ordering': ['created_at'],
            },
        ),
        migrations.AddIndex(
            model_name='workorder',
            index=models.Index(fields=['territory_id', 'status'], name='dms_site_se_territo_ade291_idx'),
        ),
        migrations.AddIndex(
            model_name='workorder',
            index=models.Index(fields=['territory_id', '-created_at'], name='dms_site_se_territo_27be04_idx'),
        ),
        migrations.AddConstraint(
            model_name='workorderasset',
            constraint=models.UniqueConstraint(fields=('work_order', 'asset'), name='uq_work_order_asset'),
        ),
    ]
