"""
Invoices, payments received and commission payouts come from DMS Sales; every Accounts table is named accounts_...
(The owner, 2026-12-24.) NOTHING IS COPIED: the tables are renamed with their rows, and the rest
is Django's own record of whose model is whose. TENANT migration -- `migrate_all_tenants`.
"""

import django.db.models.deletion
import django.utils.timezone
import uuid
from django.db import migrations, models
from shared.table_moves import renames


#: old table -> its new name
TABLES = {
    "product_accounts_bill": "accounts_bill",
    "product_accounts_billitem": "accounts_bill_line",
    "product_accounts_billattachment": "accounts_bill_file",
    "dms_sales_agentpayout": "accounts_commission_payout",
    "dms_sales_agentpayoutattachment": "accounts_commission_payout_file",
    "dms_sales_invoice": "accounts_invoice",
    "dms_sales_invoiceitem": "accounts_invoice_line",
    "dms_sales_paymentreceived": "accounts_payment_received",
    "dms_sales_paymentallocation": "accounts_payment_received_split",
    "dms_sales_paymentattachment": "accounts_payment_received_file",
    "product_accounts_paymentmade": "accounts_payment_made",
    "product_accounts_paymentmadeallocation": "accounts_payment_made_split",
    "product_accounts_paymentmadeattachment": "accounts_payment_made_file",
    "product_accounts_salesreturn": "accounts_sales_return",
    "product_accounts_salesreturnitem": "accounts_sales_return_line",
    "product_accounts_creditnote": "accounts_credit_note",
    "product_accounts_creditnoteitem": "accounts_credit_note_line",
    "product_accounts_creditnoteapplication": "accounts_credit_note_use",
}
#: new table -> its indexes, which Django names after the table
INDEXES = {
    "accounts_bill": {
        "product_acc_territo_a62f1f_idx": "accounts_bi_territo_5d5d78_idx",
        "product_acc_territo_404dbe_idx": "accounts_bi_territo_4063eb_idx",
        "product_acc_territo_d2cd8a_idx": "accounts_bi_territo_a813a4_idx",
        "product_acc_territo_67bd06_idx": "accounts_bi_territo_c4fc0d_idx",
    },
    "accounts_bill_line": {
        "product_acc_territo_f947dd_idx": "accounts_bi_territo_a6d700_idx",
    },
    "accounts_commission_payout": {
        "dms_sales_a_enquiry_ccb36c_idx": "accounts_co_enquiry_e7ca30_idx",
        "dms_sales_a_quotati_26cd41_idx": "accounts_co_quotati_4b6e7c_idx",
        "dms_sales_a_territo_84eb64_idx": "accounts_co_territo_0b4d73_idx",
    },
    "accounts_commission_payout_file": {
        "dms_sales_a_territo_a1642d_idx": "accounts_co_territo_c95178_idx",
    },
    "accounts_invoice": {
        "dms_sales_i_territo_39077d_idx": "accounts_in_territo_491ce3_idx",
        "dms_sales_i_territo_f3e68f_idx": "accounts_in_territo_ac2039_idx",
    },
    "accounts_invoice_line": {
        "dms_sales_i_territo_4efc2a_idx": "accounts_in_territo_7a33ca_idx",
    },
    "accounts_payment_received": {
        "dms_sales_p_territo_4d7498_idx": "accounts_pa_territo_d24367_idx",
        "dms_sales_p_territo_2f387d_idx": "accounts_pa_territo_609978_idx",
    },
    "accounts_payment_received_split": {
        "dms_sales_p_territo_c583ac_idx": "accounts_pa_territo_1e8de9_idx",
        "dms_sales_p_territo_dfa356_idx": "accounts_pa_territo_c94b57_idx",
    },
    "accounts_payment_received_file": {
        "dms_sales_p_territo_5aa22f_idx": "accounts_pa_territo_42f5be_idx",
    },
    "accounts_payment_made": {
        "product_acc_territo_f067a7_idx": "accounts_pa_territo_743294_idx",
        "product_acc_territo_b46adb_idx": "accounts_pa_territo_fa210c_idx",
    },
    "accounts_payment_made_split": {
        "product_acc_territo_7e697f_idx": "accounts_pa_territo_b9be14_idx",
        "product_acc_territo_39d46f_idx": "accounts_pa_territo_7b1061_idx",
    },
    "accounts_sales_return": {
        "product_acc_territo_a1013f_idx": "accounts_sa_territo_5ec0b2_idx",
        "product_acc_territo_55a2e3_idx": "accounts_sa_territo_0ef374_idx",
    },
    "accounts_sales_return_line": {
        "product_acc_territo_08212b_idx": "accounts_sa_territo_6843f6_idx",
    },
    "accounts_credit_note": {
        "product_acc_territo_8b45da_idx": "accounts_cr_territo_5711b8_idx",
        "product_acc_territo_b58518_idx": "accounts_cr_territo_8de792_idx",
    },
    "accounts_credit_note_line": {
        "product_acc_territo_413d54_idx": "accounts_cr_territo_80b8ad_idx",
    },
    "accounts_credit_note_use": {
        "product_acc_territo_3b3c72_idx": "accounts_cr_territo_37faab_idx",
        "product_acc_territo_95c564_idx": "accounts_cr_territo_d83cc0_idx",
    },
}

forwards, backwards = renames(TABLES, INDEXES)


class Migration(migrations.Migration):

    dependencies = [
        ('product_accounts', '0008_remove_expenses'),
        ('shared', '0001_shared_records'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(forwards, backwards)],
            state_operations=[
                migrations.AlterModelTable(
                    name='Bill',
                    table='accounts_bill',
                ),
                migrations.RenameIndex(
                    model_name='bill',
                    new_name='accounts_bi_territo_5d5d78_idx',
                    old_name='product_acc_territo_a62f1f_idx',
                ),
                migrations.RenameIndex(
                    model_name='bill',
                    new_name='accounts_bi_territo_4063eb_idx',
                    old_name='product_acc_territo_404dbe_idx',
                ),
                migrations.RenameIndex(
                    model_name='bill',
                    new_name='accounts_bi_territo_a813a4_idx',
                    old_name='product_acc_territo_d2cd8a_idx',
                ),
                migrations.RenameIndex(
                    model_name='bill',
                    new_name='accounts_bi_territo_c4fc0d_idx',
                    old_name='product_acc_territo_67bd06_idx',
                ),
                migrations.AlterModelTable(
                    name='BillItem',
                    table='accounts_bill_line',
                ),
                migrations.RenameIndex(
                    model_name='billitem',
                    new_name='accounts_bi_territo_a6d700_idx',
                    old_name='product_acc_territo_f947dd_idx',
                ),
                migrations.AlterModelTable(
                    name='BillAttachment',
                    table='accounts_bill_file',
                ),
                migrations.CreateModel(
                    name='AgentPayout',
                    fields=[
                        ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                        ('updated_at', models.DateTimeField(auto_now=True)),
                        ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                        ('owner_user_id', models.UUIDField(blank=True, null=True)),
                        ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                        ('territory_id', models.UUIDField(db_index=True)),
                        ('quotation', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='payouts', to='dms_sales.quotation')),
                        ('enquiry', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='lead_fee_payouts', to='dms_sales.enquiry')),
                        ('payout_type', models.CharField(default='COMMISSION', max_length=20)),
                        ('agent_id', models.UUIDField(blank=True, db_index=True, null=True)),
                        ('agent_name', models.CharField(blank=True, default='', max_length=255)),
                        ('amount', models.DecimalField(decimal_places=2, max_digits=12)),
                        ('payment_ref', models.CharField(max_length=100)),
                        ('paid_at', models.DateTimeField(default=django.utils.timezone.now)),
                        ('notes', models.TextField(blank=True, default='')),
                        ('created_by_user_id', models.UUIDField(blank=True, null=True)),
                    ],
                    options={
                        'db_table': 'accounts_commission_payout',
                        'ordering': ['-paid_at'],
                        'indexes': [models.Index(fields=['territory_id', '-paid_at'], name='accounts_co_territo_0b4d73_idx'), models.Index(fields=['quotation', '-paid_at'], name='accounts_co_quotati_4b6e7c_idx'), models.Index(fields=['enquiry', '-paid_at'], name='accounts_co_enquiry_e7ca30_idx')],
                        'constraints': [],
                    },
                ),
                migrations.CreateModel(
                    name='AgentPayoutAttachment',
                    fields=[
                        ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                        ('updated_at', models.DateTimeField(auto_now=True)),
                        ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                        ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                        ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                        ('territory_id', models.UUIDField(db_index=True)),
                        ('payout', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='attachments', to='product_accounts.agentpayout')),
                        ('file', models.FileField(upload_to='sales/agent_payouts/%Y/%m/')),
                        ('file_name', models.CharField(blank=True, default='', max_length=255)),
                        ('file_size', models.PositiveIntegerField(default=0)),
                        ('mime_type', models.CharField(blank=True, default='', max_length=100)),
                    ],
                    options={
                        'db_table': 'accounts_commission_payout_file',
                        'indexes': [models.Index(fields=['territory_id', '-created_at'], name='accounts_co_territo_c95178_idx')],
                        'constraints': [],
                    },
                ),
                migrations.CreateModel(
                    name='Invoice',
                    fields=[
                        ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                        ('updated_at', models.DateTimeField(auto_now=True)),
                        ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                        ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                        ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                        ('territory_id', models.UUIDField(db_index=True)),
                        ('enquiry', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='invoices', to='dms_sales.enquiry')),
                        ('sales_order', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='invoices', to='shared.salesorder')),
                        ('company', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='invoices', to='shared.customer')),
                        ('contact', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='invoices', to='shared.contact')),
                        ('invoice_no', models.CharField(max_length=16)),
                        ('status', models.CharField(choices=[('SENT', 'Sent'), ('PARTIALLY_PAID', 'Partially paid'), ('PAID', 'Paid'), ('VOID', 'Void')], default='SENT', max_length=20)),
                        ('invoice_date', models.DateField(default=django.utils.timezone.localdate)),
                        ('tin', models.CharField(blank=True, default='', max_length=20)),
                        ('po_number', models.CharField(blank=True, default='', max_length=50)),
                        ('seller_name', models.CharField(blank=True, default='', max_length=255)),
                        ('seller_gstin', models.CharField(blank=True, default='', max_length=15)),
                        ('seller_pan', models.CharField(blank=True, default='', max_length=10)),
                        ('seller_address', models.TextField(blank=True, default='')),
                        ('seller_state', models.CharField(blank=True, default='', max_length=100)),
                        ('seller_state_code', models.CharField(blank=True, default='', max_length=2)),
                        ('seller_phone', models.CharField(blank=True, default='', max_length=32)),
                        ('seller_email', models.EmailField(blank=True, default='', max_length=254)),
                        ('buyer_name', models.CharField(blank=True, default='', max_length=255)),
                        ('buyer_gstin', models.CharField(blank=True, default='', max_length=15)),
                        ('buyer_pan', models.CharField(blank=True, default='', max_length=10)),
                        ('contact_person', models.CharField(blank=True, default='', max_length=255)),
                        ('phone', models.CharField(blank=True, default='', max_length=20)),
                        ('email', models.EmailField(blank=True, default='', max_length=254)),
                        ('billing_address', models.TextField(blank=True, default='')),
                        ('shipping_address', models.TextField(blank=True, default='')),
                        ('place_of_supply', models.CharField(blank=True, default='', max_length=100)),
                        ('place_of_supply_code', models.CharField(blank=True, default='', max_length=2)),
                        ('tax_mode', models.CharField(choices=[('INTRA', 'CGST + SGST'), ('INTER', 'IGST')], default='INTRA', max_length=10)),
                        ('subtotal', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                        ('cgst', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                        ('sgst', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                        ('igst', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                        ('round_off', models.DecimalField(decimal_places=2, default=0, max_digits=6)),
                        ('total', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                        ('amount_paid', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                        ('balance_due', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                        ('credits_applied', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                        ('return_status', models.CharField(choices=[('NONE', 'Not returned'), ('PARTIALLY_RETURNED', 'Partially returned'), ('RETURNED', 'Returned')], default='NONE', max_length=20)),
                        ('bank_account', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='invoices', to='shared.bankaccount')),
                        ('terms', models.TextField(blank=True, default='')),
                        ('notes', models.TextField(blank=True, default='')),
                        ('issued_at', models.DateTimeField(blank=True, null=True)),
                        ('voided_at', models.DateTimeField(blank=True, null=True)),
                        ('void_reason', models.TextField(blank=True, default='')),
                    ],
                    options={
                        'db_table': 'accounts_invoice',
                        'indexes': [models.Index(fields=['territory_id', 'status'], name='accounts_in_territo_ac2039_idx'), models.Index(fields=['territory_id', '-created_at'], name='accounts_in_territo_491ce3_idx')],
                        'constraints': [models.UniqueConstraint(fields=('invoice_no',), name='uq_invoice_no'), models.CheckConstraint(condition=models.Q(('enquiry__isnull', True), ('sales_order__isnull', False), _connector='OR'), name='invoice_enquiry_needs_order')],
                    },
                ),
                migrations.CreateModel(
                    name='InvoiceItem',
                    fields=[
                        ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                        ('updated_at', models.DateTimeField(auto_now=True)),
                        ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                        ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                        ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                        ('territory_id', models.UUIDField(db_index=True)),
                        ('invoice', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='items', to='product_accounts.invoice')),
                        ('product', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='invoice_items', to='shared.productcatalog')),
                        ('description', models.CharField(max_length=500)),
                        ('hsn_code', models.CharField(blank=True, default='', max_length=20)),
                        ('unit', models.CharField(blank=True, default='', max_length=20)),
                        ('quantity', models.PositiveIntegerField(default=1)),
                        ('base_price', models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                        ('margin', models.DecimalField(decimal_places=2, default=0, max_digits=5)),
                        ('rate', models.DecimalField(decimal_places=2, max_digits=14)),
                        ('gst_rate', models.DecimalField(decimal_places=2, default=18, max_digits=5)),
                        ('taxable_amount', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                        ('cgst_amount', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                        ('sgst_amount', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                        ('igst_amount', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                        ('total_amount', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                    ],
                    options={
                        'db_table': 'accounts_invoice_line',
                        'ordering': ['created_at'],
                        'indexes': [models.Index(fields=['territory_id', 'invoice_id'], name='accounts_in_territo_7a33ca_idx')],
                        'constraints': [],
                    },
                ),
                migrations.CreateModel(
                    name='PaymentReceived',
                    fields=[
                        ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                        ('updated_at', models.DateTimeField(auto_now=True)),
                        ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                        ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                        ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                        ('territory_id', models.UUIDField(db_index=True)),
                        ('company', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='payments_received', to='shared.customer')),
                        ('contact', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='payments_received', to='shared.contact')),
                        ('customer_name', models.CharField(blank=True, default='', max_length=255)),
                        ('payment_no', models.CharField(max_length=32)),
                        ('status', models.CharField(choices=[('RECORDED', 'Recorded'), ('VOID', 'Void')], default='RECORDED', max_length=20)),
                        ('payment_date', models.DateField(default=django.utils.timezone.localdate)),
                        ('amount', models.DecimalField(decimal_places=2, max_digits=14)),
                        ('bank_charges', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                        ('mode', models.CharField(choices=[('CASH', 'Cash'), ('CHEQUE', 'Cheque'), ('BANK_TRANSFER', 'Bank transfer'), ('UPI', 'UPI'), ('CARD', 'Card'), ('OTHER', 'Other')], default='BANK_TRANSFER', max_length=20)),
                        ('reference_no', models.CharField(blank=True, default='', max_length=100)),
                        ('deposit_kind', models.CharField(choices=[('BANK', 'Bank account'), ('CASH', 'Cash in hand'), ('UNDEPOSITED_FUNDS', 'Undeposited funds')], default='BANK', max_length=20)),
                        ('bank_account', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='payments_received', to='shared.bankaccount')),
                        ('notes', models.TextField(blank=True, default='')),
                        ('recorded_at', models.DateTimeField(blank=True, null=True)),
                        ('voided_at', models.DateTimeField(blank=True, null=True)),
                        ('void_reason', models.TextField(blank=True, default='')),
                    ],
                    options={
                        'db_table': 'accounts_payment_received',
                        'indexes': [models.Index(fields=['territory_id', 'status'], name='accounts_pa_territo_609978_idx'), models.Index(fields=['territory_id', '-payment_date', '-created_at'], name='accounts_pa_territo_d24367_idx')],
                        'constraints': [models.UniqueConstraint(fields=('payment_no',), name='uq_payment_received_no'), models.CheckConstraint(condition=models.Q(('amount__gt', 0)), name='payment_received_amount_positive'), models.CheckConstraint(condition=models.Q(('bank_charges__gte', 0)), name='payment_received_bank_charges_non_negative'), models.CheckConstraint(condition=models.Q(models.Q(('bank_account__isnull', False), ('deposit_kind', 'BANK')), models.Q(models.Q(('deposit_kind', 'BANK'), _negated=True), ('bank_account__isnull', True)), _connector='OR'), name='payment_received_deposit_bank_consistency')],
                    },
                ),
                migrations.CreateModel(
                    name='PaymentAllocation',
                    fields=[
                        ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                        ('updated_at', models.DateTimeField(auto_now=True)),
                        ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                        ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                        ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                        ('territory_id', models.UUIDField(db_index=True)),
                        ('payment', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='allocations', to='product_accounts.paymentreceived')),
                        ('invoice', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='payment_allocations', to='product_accounts.invoice')),
                        ('amount', models.DecimalField(decimal_places=2, max_digits=14)),
                    ],
                    options={
                        'db_table': 'accounts_payment_received_split',
                        'indexes': [models.Index(fields=['territory_id', 'payment_id'], name='accounts_pa_territo_c94b57_idx'), models.Index(fields=['territory_id', 'invoice_id'], name='accounts_pa_territo_1e8de9_idx')],
                        'constraints': [models.UniqueConstraint(fields=('payment', 'invoice'), name='uq_payment_allocation_payment_invoice'), models.CheckConstraint(condition=models.Q(('amount__gt', 0)), name='payment_allocation_amount_positive')],
                    },
                ),
                migrations.CreateModel(
                    name='PaymentAttachment',
                    fields=[
                        ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                        ('updated_at', models.DateTimeField(auto_now=True)),
                        ('created_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                        ('updated_by_user_id', models.UUIDField(blank=True, editable=False, null=True)),
                        ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                        ('territory_id', models.UUIDField(db_index=True)),
                        ('payment', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='attachments', to='product_accounts.paymentreceived')),
                        ('file', models.FileField(upload_to='sales/payments_received/%Y/%m/')),
                        ('file_name', models.CharField(blank=True, default='', max_length=255)),
                        ('file_size', models.PositiveIntegerField(default=0)),
                        ('mime_type', models.CharField(blank=True, default='', max_length=100)),
                    ],
                    options={
                        'db_table': 'accounts_payment_received_file',
                        'indexes': [models.Index(fields=['territory_id', '-created_at'], name='accounts_pa_territo_42f5be_idx')],
                        'constraints': [],
                    },
                ),
                migrations.AlterModelTable(
                    name='PaymentMade',
                    table='accounts_payment_made',
                ),
                migrations.RenameIndex(
                    model_name='paymentmade',
                    new_name='accounts_pa_territo_743294_idx',
                    old_name='product_acc_territo_f067a7_idx',
                ),
                migrations.RenameIndex(
                    model_name='paymentmade',
                    new_name='accounts_pa_territo_fa210c_idx',
                    old_name='product_acc_territo_b46adb_idx',
                ),
                migrations.AlterModelTable(
                    name='PaymentMadeAllocation',
                    table='accounts_payment_made_split',
                ),
                migrations.RenameIndex(
                    model_name='paymentmadeallocation',
                    new_name='accounts_pa_territo_b9be14_idx',
                    old_name='product_acc_territo_7e697f_idx',
                ),
                migrations.RenameIndex(
                    model_name='paymentmadeallocation',
                    new_name='accounts_pa_territo_7b1061_idx',
                    old_name='product_acc_territo_39d46f_idx',
                ),
                migrations.AlterModelTable(
                    name='PaymentMadeAttachment',
                    table='accounts_payment_made_file',
                ),
                migrations.AlterModelTable(
                    name='SalesReturn',
                    table='accounts_sales_return',
                ),
                migrations.RenameIndex(
                    model_name='salesreturn',
                    new_name='accounts_sa_territo_5ec0b2_idx',
                    old_name='product_acc_territo_a1013f_idx',
                ),
                migrations.RenameIndex(
                    model_name='salesreturn',
                    new_name='accounts_sa_territo_0ef374_idx',
                    old_name='product_acc_territo_55a2e3_idx',
                ),
                migrations.AlterModelTable(
                    name='SalesReturnItem',
                    table='accounts_sales_return_line',
                ),
                migrations.RenameIndex(
                    model_name='salesreturnitem',
                    new_name='accounts_sa_territo_6843f6_idx',
                    old_name='product_acc_territo_08212b_idx',
                ),
                migrations.AlterModelTable(
                    name='CreditNote',
                    table='accounts_credit_note',
                ),
                migrations.RenameIndex(
                    model_name='creditnote',
                    new_name='accounts_cr_territo_5711b8_idx',
                    old_name='product_acc_territo_8b45da_idx',
                ),
                migrations.RenameIndex(
                    model_name='creditnote',
                    new_name='accounts_cr_territo_8de792_idx',
                    old_name='product_acc_territo_b58518_idx',
                ),
                migrations.AlterModelTable(
                    name='CreditNoteItem',
                    table='accounts_credit_note_line',
                ),
                migrations.RenameIndex(
                    model_name='creditnoteitem',
                    new_name='accounts_cr_territo_80b8ad_idx',
                    old_name='product_acc_territo_413d54_idx',
                ),
                migrations.AlterModelTable(
                    name='CreditNoteApplication',
                    table='accounts_credit_note_use',
                ),
                migrations.RenameIndex(
                    model_name='creditnoteapplication',
                    new_name='accounts_cr_territo_37faab_idx',
                    old_name='product_acc_territo_3b3c72_idx',
                ),
                migrations.RenameIndex(
                    model_name='creditnoteapplication',
                    new_name='accounts_cr_territo_d83cc0_idx',
                    old_name='product_acc_territo_95c564_idx',
                ),
                migrations.AlterField(
                    model_name='bill',
                    name='vendor',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='bills', to='shared.vendor'),
                ),
                migrations.AlterField(
                    model_name='bill',
                    name='purchase_order',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='bills', to='shared.purchaseorder'),
                ),
                migrations.AlterField(
                    model_name='billitem',
                    name='product',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='bill_items', to='shared.productcatalog'),
                ),
                migrations.AlterField(
                    model_name='paymentmade',
                    name='vendor',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='payments_made', to='shared.vendor'),
                ),
                migrations.AlterField(
                    model_name='paymentmade',
                    name='bank_account',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='payments_made', to='shared.bankaccount'),
                ),
                migrations.AlterField(
                    model_name='salesreturn',
                    name='customer',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='sales_returns', to='shared.customer'),
                ),
                migrations.AlterField(
                    model_name='salesreturn',
                    name='contact',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='sales_returns', to='shared.contact'),
                ),
                migrations.AlterField(
                    model_name='salesreturn',
                    name='sales_order',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='sales_returns', to='shared.salesorder'),
                ),
                migrations.AlterField(
                    model_name='salesreturn',
                    name='invoice',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='sales_returns', to='product_accounts.invoice'),
                ),
                migrations.AlterField(
                    model_name='salesreturnitem',
                    name='product',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='sales_return_items', to='shared.productcatalog'),
                ),
                migrations.AlterField(
                    model_name='salesreturnitem',
                    name='invoice_item',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='sales_return_items', to='product_accounts.invoiceitem'),
                ),
                migrations.AlterField(
                    model_name='creditnote',
                    name='customer',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='credit_notes', to='shared.customer'),
                ),
                migrations.AlterField(
                    model_name='creditnote',
                    name='contact',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='credit_notes', to='shared.contact'),
                ),
                migrations.AlterField(
                    model_name='creditnote',
                    name='invoice',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='credit_notes', to='product_accounts.invoice'),
                ),
                migrations.AlterField(
                    model_name='creditnoteitem',
                    name='product',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='credit_note_items', to='shared.productcatalog'),
                ),
                migrations.AlterField(
                    model_name='creditnoteapplication',
                    name='invoice',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='credit_applications', to='product_accounts.invoice'),
                ),
                migrations.AlterField(
                    model_name='creditnoteapplication',
                    name='bank_account',
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='credit_note_refunds', to='shared.bankaccount'),
                ),
            ],
        ),
    ]
