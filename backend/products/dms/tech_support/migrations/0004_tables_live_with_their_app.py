"""
The Tech Support tables are named dms_...
(The owner, 2026-12-24.) NOTHING IS COPIED: the tables are renamed with their rows, and the rest
is Django's own record of whose model is whose. TENANT migration -- `migrate_all_tenants`.
"""

from django.db import migrations
from shared.table_moves import renames


#: old table -> its new name
TABLES = {
    "dms_tech_support_usermanual": "dms_user_manual",
    "dms_tech_support_machinevideo": "dms_machine_video",
    "dms_tech_support_callrequest": "dms_call_request",
}
#: new table -> its indexes, which Django names after the table
INDEXES = {
    "dms_user_manual": {
        "dms_tech_su_categor_50da0a_idx": "dms_user_ma_categor_73e5e9_idx",
        "dms_tech_su_created_7c1500_idx": "dms_user_ma_created_350048_idx",
    },
    "dms_machine_video": {
        "dms_tech_su_categor_640704_idx": "dms_machine_categor_d4a659_idx",
        "dms_tech_su_created_c18a29_idx": "dms_machine_created_e47479_idx",
    },
    "dms_call_request": {
        "dms_tech_su_territo_ddfa92_idx": "dms_call_re_territo_7aa15c_idx",
        "dms_tech_su_territo_6a6438_idx": "dms_call_re_territo_229fbc_idx",
    },
}

forwards, backwards = renames(TABLES, INDEXES)


class Migration(migrations.Migration):

    dependencies = [
        ('dms_tech_support', '0003_unit_id_to_territory_id'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(forwards, backwards)],
            state_operations=[
                migrations.AlterModelTable(
                    name='UserManual',
                    table='dms_user_manual',
                ),
                migrations.RenameIndex(
                    model_name='usermanual',
                    new_name='dms_user_ma_categor_73e5e9_idx',
                    old_name='dms_tech_su_categor_50da0a_idx',
                ),
                migrations.RenameIndex(
                    model_name='usermanual',
                    new_name='dms_user_ma_created_350048_idx',
                    old_name='dms_tech_su_created_7c1500_idx',
                ),
                migrations.AlterModelTable(
                    name='MachineVideo',
                    table='dms_machine_video',
                ),
                migrations.RenameIndex(
                    model_name='machinevideo',
                    new_name='dms_machine_categor_d4a659_idx',
                    old_name='dms_tech_su_categor_640704_idx',
                ),
                migrations.RenameIndex(
                    model_name='machinevideo',
                    new_name='dms_machine_created_e47479_idx',
                    old_name='dms_tech_su_created_c18a29_idx',
                ),
                migrations.AlterModelTable(
                    name='CallRequest',
                    table='dms_call_request',
                ),
                migrations.RenameIndex(
                    model_name='callrequest',
                    new_name='dms_call_re_territo_7aa15c_idx',
                    old_name='dms_tech_su_territo_ddfa92_idx',
                ),
                migrations.RenameIndex(
                    model_name='callrequest',
                    new_name='dms_call_re_territo_229fbc_idx',
                    old_name='dms_tech_su_territo_6a6438_idx',
                ),
            ],
        ),
    ]
