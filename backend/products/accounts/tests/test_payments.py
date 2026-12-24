"""
Payments Received (customer receipts allocated against open invoices).

- Numbered PAY/<3-char CODE>/<FY4>/<NNNN>, never reused if voided.
- No advances / overpayments in v1: sum(allocations) == amount, each <= balance_due.
- Updates Invoice (SENT -> PARTIALLY_PAID -> PAID) and syncs SalesOrder (INVOICED <-> PAID).
- Voiding an invoice with payments is refused until its payments are voided.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from django.utils import timezone

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS
from core.organizations.models import Organization, OrganizationStatus, Territory
from products.accounts.exceptions import (
    InvalidPaymentAllocationError,
    InvoiceHasPaymentsError,
    InvoiceNotPayableError,
    PaymentAlreadyVoidError,
)
from products.accounts.models import DepositKind, InvoiceStatus, PaymentMode, PaymentStatus
from products.accounts.receivables import selectors as receivable_selectors
from products.accounts.receivables import services as receivable_services
from products.dms.sales import services
from products.dms.sales.models import Quotation
from products.shared import numbering
from products.shared.models import BankAccount, Customer, QuoteType, SalesOrderStatus
from products.shared.services import sales_orders as order_services
from shared.base_models import ItemPlace, item_scope, people_scope, territory_scope
from shared.exceptions import InvalidInputError, NotFoundError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

ACTOR = uuid.uuid4()
MAHARASHTRA_GSTIN = "27AAPFU0939F1ZV"
FY4 = numbering.short_financial_year(timezone.localdate())
LINE = {"description": "Plant", "base_price": 1000, "margin": 0, "gst_rate": 18, "quantity": 1}


@pytest.fixture
def org():
    organization = Organization.objects.create(
        name="Payments Co",
        slug="payments-co",
        db_name=TEST_TENANT_ALIAS,
        db_host="127.0.0.1",
        db_port=3306,
        status=OrganizationStatus.ACTIVE,
    )
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        with territory_scope(None), people_scope(None):
            yield organization
    finally:
        current_tenant_db.reset(token)


@pytest.fixture
def delhi(org):
    return Territory.objects.create(
        organization=org,
        name="Delhi Motors",
        code="DLM",
        gstin=MAHARASHTRA_GSTIN,
        state="Maharashtra",
    )


@pytest.fixture
def mumbai(org):
    return Territory.objects.create(
        organization=org,
        name="Mumbai Motors",
        code="MUM",
        gstin=MAHARASHTRA_GSTIN,
        state="Maharashtra",
    )


@pytest.fixture
def bank(delhi):
    return BankAccount.all_territories.create(
        territory_id=delhi.pk,
        bank_name="HDFC Bank",
        account_no="50200012345678",
        ifsc_code="HDFC0000123",
        is_default=True,
        is_active=True,
    )


def _company(territory, name=None):
    return Customer.all_territories.create(
        territory_id=territory.pk,
        name=name or f"Company {uuid.uuid4().hex[:8]}",
        billing_state="Maharashtra",
        shipping_state="Maharashtra",
    )


def _standalone_invoice(territory, comp, total_base=1000):
    return receivable_services.create_invoice(
        actor_user_id=ACTOR,
        territory_id=territory.pk,
        company_id=comp.id,
        lines=[{**LINE, "base_price": total_base}],
    )


def _order_invoice(territory, comp):
    enq = services.create_enquiry(
        territory_id=territory.pk,
        customer_id=comp.id,
        created_by_user_id=ACTOR,
    )
    services.save_quotation(
        enquiry_id=enq.id,
        actor_user_id=ACTOR,
        existing_quote_id=None,
        quote_data={
            "type": QuoteType.STANDARD,
            "title": "Plant",
            "status": "SENT",
            "terms": "Net 30",
            "from_details": {},
            "to_details": {},
            "items": [dict(LINE)],
            "selected_bank_id": None,
            "amc_type": "",
            "service_interval": "",
        },
    )
    quote = Quotation.objects.filter(enquiry=enq).latest("created_at")
    order = order_services.create_sales_order(
        enquiry_id=enq.id,
        quote_id=quote.id,
        actor_user_id=ACTOR,
    )
    order = order_services.confirm_sales_order(order_id=order.id, actor_user_id=ACTOR)
    inv = receivable_services.create_invoice(actor_user_id=ACTOR, order_id=order.id)
    order.refresh_from_db()
    return inv, order


class TestRecordAndVoidPayments:
    def test_full_payment_settles_invoice_and_generates_number(self, delhi, bank):
        comp = _company(delhi)
        inv = _standalone_invoice(delhi, comp)
        assert inv.balance_due == inv.total
        assert inv.amount_paid == Decimal("0.00")

        payment = receivable_services.record_payment(
            actor_user_id=ACTOR,
            territory_id=delhi.pk,
            amount=inv.total,
            mode=PaymentMode.BANK_TRANSFER,
            reference_no="UTR123456",
            deposit_kind=DepositKind.BANK,
            bank_account_id=bank.id,
            bank_charges=Decimal("25.00"),
            company_id=comp.id,
            allocations=[{"invoice_id": inv.id, "amount": inv.total}],
        )

        assert payment.payment_no == f"PAY/DLM/{FY4}/0001"
        assert payment.status == PaymentStatus.RECORDED
        assert payment.bank_charges == Decimal("25.00")

        inv.refresh_from_db()
        assert inv.status == InvoiceStatus.PAID
        assert inv.amount_paid == inv.total
        assert inv.balance_due == Decimal("0.00")

    def test_partial_payments_and_void_reverses_balance(self, delhi, bank):
        comp = _company(delhi)
        inv = _standalone_invoice(delhi, comp, total_base=1000)  # total = 1180.00

        p1 = receivable_services.record_payment(
            actor_user_id=ACTOR,
            territory_id=delhi.pk,
            amount=Decimal("500.00"),
            mode=PaymentMode.UPI,
            deposit_kind=DepositKind.BANK,
            bank_account_id=bank.id,
            allocations=[{"invoice_id": inv.id, "amount": Decimal("500.00")}],
        )
        inv.refresh_from_db()
        assert inv.status == InvoiceStatus.PARTIALLY_PAID
        assert inv.amount_paid == Decimal("500.00")
        assert inv.balance_due == Decimal("680.00")

        # Cannot void invoice while payment exists
        with pytest.raises(InvoiceHasPaymentsError):
            receivable_services.void_invoice(invoice_id=inv.id, actor_user_id=ACTOR, reason="Wrong")

        # Settle remaining balance in cash (no bank_account_id needed)
        p2 = receivable_services.record_payment(
            actor_user_id=ACTOR,
            territory_id=delhi.pk,
            amount=Decimal("680.00"),
            mode=PaymentMode.CASH,
            deposit_kind=DepositKind.CASH,
            allocations=[{"invoice_id": inv.id, "amount": Decimal("680.00")}],
        )
        assert p2.payment_no == f"PAY/DLM/{FY4}/0002"
        inv.refresh_from_db()
        assert inv.status == InvoiceStatus.PAID
        assert inv.balance_due == Decimal("0.00")

        # Void p2 -> invoice goes back to PARTIALLY_PAID
        receivable_services.void_payment(
            payment_id=p2.id, actor_user_id=ACTOR, reason="Cash returned"
        )
        inv.refresh_from_db()
        assert inv.status == InvoiceStatus.PARTIALLY_PAID
        assert inv.amount_paid == Decimal("500.00")
        assert inv.balance_due == Decimal("680.00")

        # Void p1 -> invoice goes back to SENT and can now be voided
        receivable_services.void_payment(payment_id=p1.id, actor_user_id=ACTOR, reason="Reversed")
        inv.refresh_from_db()
        assert inv.status == InvoiceStatus.SENT
        assert inv.amount_paid == Decimal("0.00")
        assert inv.balance_due == inv.total

        with pytest.raises(PaymentAlreadyVoidError):
            receivable_services.void_payment(payment_id=p1.id, actor_user_id=ACTOR, reason="Again")

    def test_multi_invoice_allocation_and_order_sync(self, delhi):
        comp = _company(delhi)
        inv1, order = _order_invoice(delhi, comp)
        inv2 = _standalone_invoice(delhi, comp, total_base=500)
        assert order.status == SalesOrderStatus.INVOICED

        # Partial payment on order's invoice -> order moves INVOICED -> PARTIALLY_PAID
        part_amt = Decimal("500.00")
        p1 = receivable_services.record_payment(
            actor_user_id=ACTOR,
            territory_id=delhi.pk,
            amount=part_amt,
            mode=PaymentMode.UPI,
            deposit_kind=DepositKind.CASH,
            allocations=[{"invoice_id": inv1.id, "amount": part_amt}],
        )
        order.refresh_from_db()
        assert order.status == SalesOrderStatus.PARTIALLY_PAID

        # Settle remaining balance of inv1 + inv2 -> order moves PARTIALLY_PAID -> PAID
        inv1.refresh_from_db()
        rem = inv1.balance_due + inv2.total
        p2 = receivable_services.record_payment(
            actor_user_id=ACTOR,
            territory_id=delhi.pk,
            amount=rem,
            mode=PaymentMode.CHEQUE,
            deposit_kind=DepositKind.UNDEPOSITED_FUNDS,
            allocations=[
                {"invoice_id": inv1.id, "amount": inv1.balance_due},
                {"invoice_id": inv2.id, "amount": inv2.total},
            ],
        )

        inv1.refresh_from_db()
        inv2.refresh_from_db()
        order.refresh_from_db()
        assert inv1.status == InvoiceStatus.PAID
        assert inv2.status == InvoiceStatus.PAID
        assert order.status == SalesOrderStatus.PAID

        # Voiding p2 moves order back to PARTIALLY_PAID; voiding p1 moves back to INVOICED
        receivable_services.void_payment(
            payment_id=p2.id, actor_user_id=ACTOR, reason="Cheque bounced"
        )
        order.refresh_from_db()
        assert order.status == SalesOrderStatus.PARTIALLY_PAID

        receivable_services.void_payment(
            payment_id=p1.id, actor_user_id=ACTOR, reason="UPI reversed"
        )
        order.refresh_from_db()
        assert order.status == SalesOrderStatus.INVOICED

    def test_validation_refuses_overpayment_advance_and_bad_targets(self, delhi, bank):
        comp1 = _company(delhi, "Customer One")
        comp2 = _company(delhi, "Customer Two")
        inv1 = _standalone_invoice(delhi, comp1, total_base=1000)
        inv2 = _standalone_invoice(delhi, comp2, total_base=1000)

        # Unallocated / advance refused
        with pytest.raises(InvalidPaymentAllocationError):
            receivable_services.record_payment(
                actor_user_id=ACTOR,
                territory_id=delhi.pk,
                amount=Decimal("2000.00"),
                deposit_kind=DepositKind.CASH,
                allocations=[{"invoice_id": inv1.id, "amount": inv1.total}],
            )

        # Overpayment on single invoice refused
        with pytest.raises(InvalidPaymentAllocationError):
            receivable_services.record_payment(
                actor_user_id=ACTOR,
                territory_id=delhi.pk,
                amount=inv1.total + Decimal("1.00"),
                deposit_kind=DepositKind.CASH,
                allocations=[{"invoice_id": inv1.id, "amount": inv1.total + Decimal("1.00")}],
            )

        # Cross-customer invoice allocation refused
        with pytest.raises(InvalidPaymentAllocationError):
            receivable_services.record_payment(
                actor_user_id=ACTOR,
                territory_id=delhi.pk,
                amount=inv1.total + inv2.total,
                deposit_kind=DepositKind.CASH,
                company_id=comp1.id,
                allocations=[
                    {"invoice_id": inv1.id, "amount": inv1.total},
                    {"invoice_id": inv2.id, "amount": inv2.total},
                ],
            )

        # Bank deposit requires bank_account_id
        with pytest.raises(InvalidInputError):
            receivable_services.record_payment(
                actor_user_id=ACTOR,
                territory_id=delhi.pk,
                amount=inv1.total,
                deposit_kind=DepositKind.BANK,
                bank_account_id=None,
                allocations=[{"invoice_id": inv1.id, "amount": inv1.total}],
            )

        # Voided invoice cannot receive payment
        receivable_services.void_invoice(
            invoice_id=inv2.id, actor_user_id=ACTOR, reason="Cancelled"
        )
        with pytest.raises(InvoiceNotPayableError):
            receivable_services.record_payment(
                actor_user_id=ACTOR,
                territory_id=delhi.pk,
                amount=inv2.total,
                deposit_kind=DepositKind.BANK,
                bank_account_id=bank.id,
                allocations=[{"invoice_id": inv2.id, "amount": inv2.total}],
            )

    def test_territory_isolation(self, delhi, mumbai):
        comp = _company(delhi)
        inv = _standalone_invoice(delhi, comp)

        with territory_scope({mumbai.pk}), people_scope(None):
            assert list(receivable_selectors.list_open_invoices()) == []
            with pytest.raises(NotFoundError):
                receivable_services.record_payment(
                    actor_user_id=ACTOR,
                    territory_id=mumbai.pk,
                    amount=inv.total,
                    deposit_kind=DepositKind.CASH,
                    allocations=[{"invoice_id": inv.id, "amount": inv.total}],
                )


class TestTheAccountMoneyLandsIn:
    """R4 (2026-12-19): the payment's own territory's, or its invoice's -- nobody else's."""

    def _pay(self, org, invoice, filed_at, account):
        root = Territory.objects.root_for(org)
        with item_scope(ItemPlace(territory_id=root.pk, root_id=root.pk, sees_everything=True)):
            return receivable_services.record_payment(
                actor_user_id=ACTOR,
                territory_id=filed_at.pk,
                amount=invoice.total,
                bank_account_id=account.id,
                allocations=[{"invoice_id": invoice.id, "amount": invoice.total}],
            )

    def _account(self, territory, name):
        return BankAccount.all_territories.create(
            territory_id=territory.pk, bank_name=name, account_no="1", ifsc_code="I"
        )

    def test_the_invoices_territorys_though_filed_elsewhere(self, org, delhi, mumbai, bank):
        invoice = _standalone_invoice(delhi, _company(delhi))
        payment = self._pay(org, invoice, mumbai, bank)
        assert (payment.territory_id, payment.bank_account_id) == (mumbai.pk, bank.pk)

    def test_where_it_is_filed(self, org, delhi, mumbai):
        invoice = _standalone_invoice(delhi, _company(delhi))
        account = self._account(mumbai, "Mumbai bank")
        assert self._pay(org, invoice, mumbai, account).bank_account_id == account.pk

    def test_a_third_territorys_is_refused(self, org, delhi, mumbai):
        invoice = _standalone_invoice(delhi, _company(delhi))
        pune = Territory.objects.create(
            organization=org, name="Pune", code="PUN", gstin=MAHARASHTRA_GSTIN
        )
        with pytest.raises(InvalidInputError):
            self._pay(org, invoice, mumbai, self._account(pune, "Pune bank"))
        invoice.refresh_from_db()
        assert invoice.status != InvoiceStatus.PAID
