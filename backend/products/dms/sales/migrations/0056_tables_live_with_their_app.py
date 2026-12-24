"""
What is left is what DMS alone makes: enquiries, follow-ups, quotations, techno-commercial documents.
(The owner, 2026-12-24.) NOTHING IS COPIED: the tables are renamed with their rows, and the rest
is Django's own record of whose model is whose. TENANT migration -- `migrate_all_tenants`.
"""

import django.db.models.deletion
from django.db import migrations, models
from shared.table_moves import renames


#: old table -> its new name
TABLES = {
    "dms_sales_enquiry": "dms_enquiry",
    "dms_sales_followup": "dms_enquiry_followup",
    "dms_sales_quotation": "dms_quotation",
    "dms_sales_quotationitem": "dms_quotation_line",
    "dms_sales_technocommercialdocument": "dms_techno_commercial",
}
#: new table -> its indexes, which Django names after the table
INDEXES = {
    "dms_enquiry": {
        "dms_sales_e_territo_ba15f0_idx": "dms_enquiry_territo_8ef229_idx",
        "dms_sales_e_territo_795157_idx": "dms_enquiry_territo_2e5dca_idx",
    },
    "dms_enquiry_followup": {
        "dms_sales_f_territo_447b39_idx": "dms_enquiry_territo_ffea42_idx",
    },
    "dms_quotation": {
        "dms_sales_q_territo_8be51b_idx": "dms_quotati_territo_c46f27_idx",
        "dms_sales_q_territo_a3efd7_idx": "dms_quotati_territo_18a4ee_idx",
        "dms_sales_q_territo_7ad1d3_idx": "dms_quotati_territo_f6a7ed_idx",
    },
    "dms_quotation_line": {
        "dms_sales_q_territo_5b8255_idx": "dms_quotati_territo_673a5e_idx",
    },
    "dms_techno_commercial": {
        "dms_sales_t_territo_c77a7f_idx": "dms_techno__territo_2d9b0b_idx",
        "dms_sales_t_territo_f70f3e_idx": "dms_techno__territo_b88c43_idx",
    },
}

forwards, backwards = renames(TABLES, INDEXES)


class Migration(migrations.Migration):

    dependencies = [
        ('dms_purchase', '0006_tables_live_with_their_app'),
        ('dms_sales', '0055_techno_commercial_customer'),
        ('dms_tools', '0013_tables_live_with_their_app'),
        ('product_accounts', '0009_tables_live_with_their_app'),
        ('product_inventory', '0007_tables_live_with_their_app'),
        ('product_procurement', '0002_tables_live_with_their_app'),
        ('shared', '0001_shared_records'),
        ('sms_services', '0041_tables_live_with_their_app'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(forwards, backwards)],
            state_operations=[
                migrations.AlterModelTable(
                    name='Enquiry',
                    table='dms_enquiry',
                ),
                migrations.RenameIndex(
                    model_name='enquiry',
                    new_name='dms_enquiry_territo_8ef229_idx',
                    old_name='dms_sales_e_territo_ba15f0_idx',
                ),
                migrations.RenameIndex(
                    model_name='enquiry',
                    new_name='dms_enquiry_territo_2e5dca_idx',
                    old_name='dms_sales_e_territo_795157_idx',
                ),
                migrations.AlterModelTable(
                    name='Followup',
                    table='dms_enquiry_followup',
                ),
                migrations.RenameIndex(
                    model_name='followup',
                    new_name='dms_enquiry_territo_ffea42_idx',
                    old_name='dms_sales_f_territo_447b39_idx',
                ),
                migrations.AlterModelTable(
                    name='Quotation',
                    table='dms_quotation',
                ),
                migrations.RenameIndex(
                    model_name='quotation',
                    new_name='dms_quotati_territo_c46f27_idx',
                    old_name='dms_sales_q_territo_8be51b_idx',
                ),
                migrations.RenameIndex(
                    model_name='quotation',
                    new_name='dms_quotati_territo_18a4ee_idx',
                    old_name='dms_sales_q_territo_a3efd7_idx',
                ),
                migrations.RenameIndex(
                    model_name='quotation',
                    new_name='dms_quotati_territo_f6a7ed_idx',
                    old_name='dms_sales_q_territo_7ad1d3_idx',
                ),
                migrations.AlterModelTable(
                    name='QuotationItem',
                    table='dms_quotation_line',
                ),
                migrations.RenameIndex(
                    model_name='quotationitem',
                    new_name='dms_quotati_territo_673a5e_idx',
                    old_name='dms_sales_q_territo_5b8255_idx',
                ),
                migrations.AlterModelTable(
                    name='TechnoCommercialDocument',
                    table='dms_techno_commercial',
                ),
                migrations.RenameIndex(
                    model_name='technocommercialdocument',
                    new_name='dms_techno__territo_2d9b0b_idx',
                    old_name='dms_sales_t_territo_c77a7f_idx',
                ),
                migrations.RenameIndex(
                    model_name='technocommercialdocument',
                    new_name='dms_techno__territo_b88c43_idx',
                    old_name='dms_sales_t_territo_f70f3e_idx',
                ),
                migrations.AlterField(
                    model_name='enquiry',
                    name='customer',
                    field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='enquiries', to='shared.customer'),
                ),
                migrations.AlterField(
                    model_name='enquiry',
                    name='contact',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='enquiries', to='shared.contact'),
                ),
                migrations.AlterField(
                    model_name='quotation',
                    name='customer',
                    field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='quotations', to='shared.customer'),
                ),
                migrations.AlterField(
                    model_name='quotation',
                    name='contact',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='quotations', to='shared.contact'),
                ),
                migrations.AlterField(
                    model_name='quotation',
                    name='bank_account',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='quotations', to='shared.bankaccount'),
                ),
                migrations.AlterField(
                    model_name='quotationitem',
                    name='product',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='quotation_items', to='shared.productcatalog'),
                ),
                migrations.AlterField(
                    model_name='technocommercialdocument',
                    name='customer',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='techno_commercial_documents', to='shared.customer'),
                ),
                migrations.AlterField(
                    model_name='technocommercialdocument',
                    name='site',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='techno_commercial_documents', to='shared.confirmedsite'),
                ),
                migrations.DeleteModel(
                    name='AgentPayoutAttachment',
                ),
                migrations.DeleteModel(
                    name='AgentPayout',
                ),
                migrations.DeleteModel(
                    name='SalesStatusChange',
                ),
                migrations.DeleteModel(
                    name='InvoiceItem',
                ),
                migrations.DeleteModel(
                    name='PaymentAllocation',
                ),
                migrations.DeleteModel(
                    name='Invoice',
                ),
                migrations.DeleteModel(
                    name='PaymentAttachment',
                ),
                migrations.DeleteModel(
                    name='PaymentReceived',
                ),
                migrations.DeleteModel(
                    name='BankAccount',
                ),
                migrations.DeleteModel(
                    name='Contact',
                ),
                migrations.DeleteModel(
                    name='PackageItem',
                ),
                migrations.DeleteModel(
                    name='SalesOrderItem',
                ),
                migrations.DeleteModel(
                    name='ProductCatalog',
                ),
                migrations.DeleteModel(
                    name='Package',
                ),
                migrations.DeleteModel(
                    name='SalesOrder',
                ),
                migrations.DeleteModel(
                    name='ConfirmedSite',
                ),
                migrations.DeleteModel(
                    name='Customer',
                ),
            ],
        ),
    ]
