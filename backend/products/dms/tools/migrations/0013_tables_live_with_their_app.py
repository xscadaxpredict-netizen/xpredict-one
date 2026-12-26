"""
The Tools tables are named dms_...; their links follow the sites and assets.
(The owner, 2026-12-24.) NOTHING IS COPIED: the tables are renamed with their rows, and the rest
is Django's own record of whose model is whose. TENANT migration -- `migrate_all_tenants`.
"""

import django.db.models.deletion
from django.db import migrations, models
from shared.table_moves import renames


#: old table -> its new name
TABLES = {
    "dms_tools_marketingasset": "dms_marketing_material",
    "dms_tools_calculatorsettings": "dms_calculator_settings",
    "dms_tools_ecdosingcalculation": "dms_ec_calculation",
    "dms_tools_feasibilityreport": "dms_feasibility_report",
    "dms_tools_feasibilitylineitem": "dms_feasibility_line",
    "dms_tools_feasibilityattachment": "dms_feasibility_file",
}
#: new table -> its indexes, which Django names after the table
INDEXES = {
    "dms_marketing_material": {
        "dms_tools_m_created_31d2fe_idx": "dms_marketi_created_c9d1f7_idx",
        "dms_tools_m_materia_5661ee_idx": "dms_marketi_materia_2fdea2_idx",
    },
    "dms_calculator_settings": {
        "dms_tools_c_created_42eaf8_idx": "dms_calcula_created_9b8044_idx",
    },
    "dms_ec_calculation": {
        "dms_tools_e_territo_40706f_idx": "dms_ec_calc_territo_3a6dc6_idx",
        "dms_tools_e_territo_349e6d_idx": "dms_ec_calc_territo_4295fb_idx",
    },
    "dms_feasibility_report": {
        "dms_tools_f_created_2c257c_idx": "dms_feasibi_created_659308_idx",
        "dms_tools_f_proposa_413e69_idx": "dms_feasibi_proposa_64da95_idx",
        "dms_tools_f_site_na_bf4286_idx": "dms_feasibi_site_na_0e4179_idx",
        "dms_tools_f_status_a7a0f2_idx": "dms_feasibi_status_5de493_idx",
    },
    "dms_feasibility_line": {
        "dms_tools_f_created_f64fcb_idx": "dms_feasibi_created_9ad698_idx",
        "dms_tools_f_report__c8a8f3_idx": "dms_feasibi_report__23c8c9_idx",
    },
    "dms_feasibility_file": {
        "dms_tools_f_created_b399ec_idx": "dms_feasibi_created_70b9ff_idx",
        "dms_tools_f_report__85da73_idx": "dms_feasibi_report__df821b_idx",
    },
}

forwards, backwards = renames(TABLES, INDEXES)


class Migration(migrations.Migration):

    dependencies = [
        ('dms_tools', '0012_ecdosingcalculation_asset_feasibilityreport_asset'),
        ('shared', '0001_shared_records'),
        ('sms_services', '0041_tables_live_with_their_app'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(forwards, backwards)],
            state_operations=[
                migrations.AlterModelTable(
                    name='MarketingAsset',
                    table='dms_marketing_material',
                ),
                migrations.RenameIndex(
                    model_name='marketingasset',
                    new_name='dms_marketi_created_c9d1f7_idx',
                    old_name='dms_tools_m_created_31d2fe_idx',
                ),
                migrations.RenameIndex(
                    model_name='marketingasset',
                    new_name='dms_marketi_materia_2fdea2_idx',
                    old_name='dms_tools_m_materia_5661ee_idx',
                ),
                migrations.AlterModelTable(
                    name='CalculatorSettings',
                    table='dms_calculator_settings',
                ),
                migrations.RenameIndex(
                    model_name='calculatorsettings',
                    new_name='dms_calcula_created_9b8044_idx',
                    old_name='dms_tools_c_created_42eaf8_idx',
                ),
                migrations.AlterModelTable(
                    name='ECDosingCalculation',
                    table='dms_ec_calculation',
                ),
                migrations.RenameIndex(
                    model_name='ecdosingcalculation',
                    new_name='dms_ec_calc_territo_3a6dc6_idx',
                    old_name='dms_tools_e_territo_40706f_idx',
                ),
                migrations.RenameIndex(
                    model_name='ecdosingcalculation',
                    new_name='dms_ec_calc_territo_4295fb_idx',
                    old_name='dms_tools_e_territo_349e6d_idx',
                ),
                migrations.AlterModelTable(
                    name='FeasibilityReport',
                    table='dms_feasibility_report',
                ),
                migrations.RenameIndex(
                    model_name='feasibilityreport',
                    new_name='dms_feasibi_created_659308_idx',
                    old_name='dms_tools_f_created_2c257c_idx',
                ),
                migrations.RenameIndex(
                    model_name='feasibilityreport',
                    new_name='dms_feasibi_proposa_64da95_idx',
                    old_name='dms_tools_f_proposa_413e69_idx',
                ),
                migrations.RenameIndex(
                    model_name='feasibilityreport',
                    new_name='dms_feasibi_site_na_0e4179_idx',
                    old_name='dms_tools_f_site_na_bf4286_idx',
                ),
                migrations.RenameIndex(
                    model_name='feasibilityreport',
                    new_name='dms_feasibi_status_5de493_idx',
                    old_name='dms_tools_f_status_a7a0f2_idx',
                ),
                migrations.AlterModelTable(
                    name='FeasibilityLineItem',
                    table='dms_feasibility_line',
                ),
                migrations.RenameIndex(
                    model_name='feasibilitylineitem',
                    new_name='dms_feasibi_created_9ad698_idx',
                    old_name='dms_tools_f_created_f64fcb_idx',
                ),
                migrations.RenameIndex(
                    model_name='feasibilitylineitem',
                    new_name='dms_feasibi_report__23c8c9_idx',
                    old_name='dms_tools_f_report__c8a8f3_idx',
                ),
                migrations.AlterModelTable(
                    name='FeasibilityAttachment',
                    table='dms_feasibility_file',
                ),
                migrations.RenameIndex(
                    model_name='feasibilityattachment',
                    new_name='dms_feasibi_created_70b9ff_idx',
                    old_name='dms_tools_f_created_b399ec_idx',
                ),
                migrations.RenameIndex(
                    model_name='feasibilityattachment',
                    new_name='dms_feasibi_report__df821b_idx',
                    old_name='dms_tools_f_report__85da73_idx',
                ),
                migrations.AlterField(
                    model_name='ecdosingcalculation',
                    name='site',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='ec_calculations', to='shared.confirmedsite'),
                ),
                migrations.AlterField(
                    model_name='feasibilityreport',
                    name='site',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='feasibility_reports', to='shared.confirmedsite'),
                ),
            ],
        ),
    ]
