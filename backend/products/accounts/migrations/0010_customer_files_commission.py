"""
Three clean-ups with the move (the owner, 2026-12-24). TENANT migration.

- `company` on an invoice and a payment received was the old word for the CUSTOMER: renamed.
- Their files, and those of bills, payments made and commissions, are in `shared_file` now.
- A PAID COMMISSION WAS WRITTEN TWICE: in the payouts, and in columns on the quotation / enquiry.
  The columns go (`dms_sales/0057`). One paid before payouts existed has only the columns, so it
  gets its payout here first: no payment is forgotten.
"""

import uuid
from decimal import Decimal

from django.db import migrations

from shared.table_moves import refuse_unless_moved

FILES = {
    "BillAttachment": ("accounts_bill_file", "bill_id"),
    "PaymentMadeAttachment": ("accounts_payment_made_file", "payment_made_id"),
    "PaymentAttachment": ("accounts_payment_received_file", "payment_received_id"),
    "AgentPayoutAttachment": ("accounts_commission_payout_file", "commission_payout_id"),
}


def payouts_for_payments_without_one(apps, schema_editor):
    alias = schema_editor.connection.alias
    payouts = apps.get_model("product_accounts", "AgentPayout").objects.using(alias)
    paid = (
        ("Quotation", "quotation", "COMMISSION", "commission_amount", "commission_payment_ref",
         "commission_paid_at"),
        ("Enquiry", "enquiry", "LEAD_FEE", "lead_fee", "lead_fee_payment_ref", "lead_fee_paid_at"),
    )
    for model, link, kind, amount, ref, when in paid:
        for record in (
            apps.get_model("dms_sales", model)
            .objects.using(alias)
            .filter(**{f"{when}__isnull": False})
        ):
            # By id: assigning the record itself would ask the router for the open company.
            its = {f"{link}_id": record.pk}
            if payouts.filter(**its).exists():
                continue
            payouts.create(
                id=uuid.uuid4(),
                territory_id=record.territory_id,
                payout_type=kind,
                agent_id=record.agent_id,
                agent_name=record.agent_name,
                amount=getattr(record, amount) or Decimal("0"),
                payment_ref=getattr(record, ref),
                paid_at=getattr(record, when),
                notes="From the quotation's or enquiry's own record of it (2026-12-24).",
                created_by_user_id=record.updated_by_user_id,
                owner_user_id=record.updated_by_user_id,
                **its,
            )


class Migration(migrations.Migration):
    dependencies = [
        ("product_accounts", "0009_tables_live_with_their_app"),
        ("dms_sales", "0056_tables_live_with_their_app"),
        ("shared", "0003_one_file_table"),
    ]

    operations = [
        migrations.RenameField("invoice", "company", "customer"),
        migrations.RenameField("paymentreceived", "company", "customer"),
        migrations.RunPython(payouts_for_payments_without_one, migrations.RunPython.noop),
        *(
            operation
            for model, (table, link) in FILES.items()
            for operation in (
                migrations.RunPython(
                    refuse_unless_moved(table, "shared_file", link), migrations.RunPython.noop
                ),
                migrations.DeleteModel(name=model),
            )
        ),
    ]
