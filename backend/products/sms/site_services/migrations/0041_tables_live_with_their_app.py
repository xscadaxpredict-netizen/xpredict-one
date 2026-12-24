"""
AMC types went to `shared`; every SMS table is named sms_...
(The owner, 2026-12-24.) NOTHING IS COPIED: the tables are renamed with their rows, and the rest
is Django's own record of whose model is whose. TENANT migration -- `migrate_all_tenants`.
"""

import django.db.models.deletion
from django.db import migrations, models
from shared.table_moves import renames


#: old table -> its new name
TABLES = {
    "sms_services_asset": "sms_asset",
    "sms_services_servicerequest": "sms_request",
    "sms_services_requestasset": "sms_request_asset",
    "sms_services_amcplan": "sms_amc_plan",
    "sms_services_amcplanclause": "sms_amc_plan_clause",
    "sms_services_amcplanasset": "sms_amc_plan_asset",
    "sms_services_maintenanceschedule": "sms_schedule",
    "sms_services_workorder": "sms_work_order",
    "sms_services_workorderasset": "sms_work_order_asset",
    "sms_services_workorderitem": "sms_work_order_line",
    "sms_services_serviceappointment": "sms_appointment",
    "sms_services_serviceappointmentline": "sms_appointment_line",
    "sms_services_appointmentreport": "sms_report",
    "sms_services_appointmentreportitem": "sms_report_line",
    "sms_services_appointmentreportphoto": "sms_report_photo",
    "sms_services_maintenancescheduleitem": "sms_schedule_line",
}
#: new table -> its indexes, which Django names after the table
INDEXES = {
    "sms_asset": {
        "sms_service_territo_92747d_idx": "sms_asset_territo_af6c9e_idx",
        "sms_service_territo_ecef1e_idx": "sms_asset_territo_00f3fa_idx",
    },
    "sms_request": {
        "sms_service_territo_a05266_idx": "sms_request_territo_3c4058_idx",
        "sms_service_territo_afdec1_idx": "sms_request_territo_d05cb0_idx",
    },
    "sms_amc_plan": {
        "sms_service_territo_0a4429_idx": "sms_amc_pla_territo_cab9ac_idx",
        "sms_service_territo_cabffd_idx": "sms_amc_pla_territo_253455_idx",
    },
    "sms_schedule": {
        "sms_service_territo_d2ea58_idx": "sms_schedul_territo_5fe5a5_idx",
    },
    "sms_work_order": {
        "sms_service_territo_53f7c5_idx": "sms_work_or_territo_d1e186_idx",
        "sms_service_territo_3b13fa_idx": "sms_work_or_territo_ec9b69_idx",
    },
    "sms_appointment": {
        "sms_service_territo_cc8cd6_idx": "sms_appoint_territo_44d32a_idx",
    },
    "sms_report": {
        "sms_service_territo_b93864_idx": "sms_report_territo_8a5ae3_idx",
    },
}

forwards, backwards = renames(TABLES, INDEXES)


class Migration(migrations.Migration):

    dependencies = [
        ('shared', '0001_shared_records'),
        ('sms_services', '0040_merge_amc_type_shared'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(forwards, backwards)],
            state_operations=[
                migrations.AlterModelTable(
                    name='Asset',
                    table='sms_asset',
                ),
                migrations.RenameIndex(
                    model_name='asset',
                    new_name='sms_asset_territo_af6c9e_idx',
                    old_name='sms_service_territo_92747d_idx',
                ),
                migrations.RenameIndex(
                    model_name='asset',
                    new_name='sms_asset_territo_00f3fa_idx',
                    old_name='sms_service_territo_ecef1e_idx',
                ),
                migrations.AlterModelTable(
                    name='ServiceRequest',
                    table='sms_request',
                ),
                migrations.RenameIndex(
                    model_name='servicerequest',
                    new_name='sms_request_territo_3c4058_idx',
                    old_name='sms_service_territo_a05266_idx',
                ),
                migrations.RenameIndex(
                    model_name='servicerequest',
                    new_name='sms_request_territo_d05cb0_idx',
                    old_name='sms_service_territo_afdec1_idx',
                ),
                migrations.AlterModelTable(
                    name='RequestAsset',
                    table='sms_request_asset',
                ),
                migrations.AlterModelTable(
                    name='AmcPlan',
                    table='sms_amc_plan',
                ),
                migrations.RenameIndex(
                    model_name='amcplan',
                    new_name='sms_amc_pla_territo_cab9ac_idx',
                    old_name='sms_service_territo_0a4429_idx',
                ),
                migrations.RenameIndex(
                    model_name='amcplan',
                    new_name='sms_amc_pla_territo_253455_idx',
                    old_name='sms_service_territo_cabffd_idx',
                ),
                migrations.AlterModelTable(
                    name='AmcPlanClause',
                    table='sms_amc_plan_clause',
                ),
                migrations.AlterModelTable(
                    name='AmcPlanAsset',
                    table='sms_amc_plan_asset',
                ),
                migrations.AlterModelTable(
                    name='MaintenanceSchedule',
                    table='sms_schedule',
                ),
                migrations.RenameIndex(
                    model_name='maintenanceschedule',
                    new_name='sms_schedul_territo_5fe5a5_idx',
                    old_name='sms_service_territo_d2ea58_idx',
                ),
                migrations.AlterModelTable(
                    name='WorkOrder',
                    table='sms_work_order',
                ),
                migrations.RenameIndex(
                    model_name='workorder',
                    new_name='sms_work_or_territo_d1e186_idx',
                    old_name='sms_service_territo_53f7c5_idx',
                ),
                migrations.RenameIndex(
                    model_name='workorder',
                    new_name='sms_work_or_territo_ec9b69_idx',
                    old_name='sms_service_territo_3b13fa_idx',
                ),
                migrations.AlterModelTable(
                    name='WorkOrderAsset',
                    table='sms_work_order_asset',
                ),
                migrations.AlterModelTable(
                    name='WorkOrderItem',
                    table='sms_work_order_line',
                ),
                migrations.AlterModelTable(
                    name='ServiceAppointment',
                    table='sms_appointment',
                ),
                migrations.RenameIndex(
                    model_name='serviceappointment',
                    new_name='sms_appoint_territo_44d32a_idx',
                    old_name='sms_service_territo_cc8cd6_idx',
                ),
                migrations.AlterModelTable(
                    name='ServiceAppointmentLine',
                    table='sms_appointment_line',
                ),
                migrations.AlterModelTable(
                    name='AppointmentReport',
                    table='sms_report',
                ),
                migrations.RenameIndex(
                    model_name='appointmentreport',
                    new_name='sms_report_territo_8a5ae3_idx',
                    old_name='sms_service_territo_b93864_idx',
                ),
                migrations.AlterModelTable(
                    name='AppointmentReportItem',
                    table='sms_report_line',
                ),
                migrations.AlterModelTable(
                    name='AppointmentReportPhoto',
                    table='sms_report_photo',
                ),
                migrations.AlterModelTable(
                    name='MaintenanceScheduleItem',
                    table='sms_schedule_line',
                ),
                migrations.AlterField(
                    model_name='asset',
                    name='item',
                    field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='assets', to='shared.productcatalog'),
                ),
                migrations.AlterField(
                    model_name='asset',
                    name='customer',
                    field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='assets', to='shared.customer'),
                ),
                migrations.AlterField(
                    model_name='asset',
                    name='contact',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='assets', to='shared.contact'),
                ),
                migrations.AlterField(
                    model_name='servicerequest',
                    name='customer',
                    field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='service_requests', to='shared.customer'),
                ),
                migrations.AlterField(
                    model_name='servicerequest',
                    name='contact',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='service_requests', to='shared.contact'),
                ),
                migrations.AlterField(
                    model_name='workorder',
                    name='customer',
                    field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='work_orders', to='shared.customer'),
                ),
                migrations.AlterField(
                    model_name='workorder',
                    name='contact',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='work_orders', to='shared.contact'),
                ),
                migrations.AlterField(
                    model_name='workorderitem',
                    name='product',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='work_order_items', to='shared.productcatalog'),
                ),
                migrations.AlterField(
                    model_name='appointmentreportitem',
                    name='product',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='appointment_report_items', to='shared.productcatalog'),
                ),
                migrations.AlterField(
                    model_name='amcplan',
                    name='customer',
                    field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='amc_plans', to='shared.customer'),
                ),
                migrations.AlterField(
                    model_name='amcplan',
                    name='plan_type',
                    field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='plans', to='shared.amcplantype'),
                ),
                migrations.AlterField(
                    model_name='maintenancescheduleitem',
                    name='product',
                    field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='maintenance_schedule_items', to='shared.productcatalog'),
                ),
                migrations.DeleteModel(
                    name='AmcPlanTypeClause',
                ),
                migrations.DeleteModel(
                    name='AmcPlanTypeDocument',
                ),
                migrations.DeleteModel(
                    name='AmcPlanType',
                ),
            ],
        ),
    ]
