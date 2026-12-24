"""
SALES RETURNS -> CREDIT NOTES -> INVOICES (the owner, 2026-12-15).

- A return against an invoice takes only its lines, never more than is left to
  return (across every return not cancelled).
- The invoice KEEPS its payment status and gains a tag: Partially returned /
  Returned, from RECEIVED returns.
- Mark received raises the credit note at the invoice's rates. If the invoice
  still has something due, the credit is applied to it at once (Sent ->
  Partially paid / Paid); a paid invoice's credit note stays Open to refund.
- A credit note applies only to its own customer's invoices; voiding needs a reason.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS
from core.organizations.models import Organization, OrganizationStatus, Territory
from products.accounts import services
from products.accounts.models import (
    CreditNoteStatus,
    DepositKind,
    InvoiceReturnStatus,
    InvoiceStatus,
    PaymentMode,
    SalesReturnStatus,
)
from products.accounts.receivables import services as receivable_services
from products.shared.models import Customer
from shared.base_models import people_scope, territory_scope
from shared.exceptions import ConflictError, InvalidInputError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

ACTOR = uuid.uuid4()
GSTIN = "27AAPFU0939F1ZV"


def line(name, price):
    return {"description": name, "base_price": price, "margin": 0, "gst_rate": 18, "quantity": 2}


@pytest.fixture
def org():
    organization = Organization.objects.create(
        name="Returns Co",
        slug="returns-co",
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
def pune(org):
    return Territory.objects.create(
        organization=org, name="Pune Motors", code="PUN", gstin=GSTIN, state="Maharashtra"
    )


def company(place, name=None):
    return Customer.all_territories.create(
        territory_id=place.pk,
        name=name or f"Co {uuid.uuid4().hex[:6]}",
        billing_state="Maharashtra",
        shipping_state="Maharashtra",
    )


def invoice(place, comp):
    """Three lines, two of each: 2x1000 + 2x500 + 2x250 = 3500 + 18% = 4130."""
    return receivable_services.create_invoice(
        actor_user_id=ACTOR,
        territory_id=place.pk,
        company_id=comp.id,
        lines=[line("Pump", 1000), line("Filter", 500), line("Valve", 250)],
    )


def pay_in_full(inv):
    receivable_services.record_payment(
        actor_user_id=ACTOR,
        amount=inv.total,
        mode=PaymentMode.CASH,
        deposit_kind=DepositKind.CASH,
        allocations=[{"invoice_id": inv.id, "amount": inv.total}],
    )
    inv.refresh_from_db()
    return inv


def a_return(inv, picks):
    """`picks`: invoice line description -> quantity to return."""
    lines = {i.description: i for i in inv.items.all()}
    items = [
        {
            "invoice_item_id": lines[name].id,
            "description": name,
            "quantity": qty,
            "rate": "1",
            "gst_rate": "0",
        }
        for name, qty in picks.items()
    ]
    return services.create_sales_return(
        territory_id=inv.territory_id, actor_user_id=ACTOR, invoice_id=inv.id, items=items
    )


def receive(sr):
    services.receive_sales_return(return_id=sr.id, actor_user_id=ACTOR)
    sr.refresh_from_db()
    return sr


class TestReturnLines:
    def test_only_the_invoices_lines_and_never_more_than_invoiced(self, pune):
        inv = invoice(pune, company(pune))
        with pytest.raises(InvalidInputError, match="one of its lines"):
            services.create_sales_return(
                territory_id=pune.pk,
                actor_user_id=ACTOR,
                invoice_id=inv.id,
                items=[{"description": "Something else", "quantity": 1}],
            )
        with pytest.raises(ConflictError, match="only 2 of the 2"):
            a_return(inv, {"Pump": 3})

        a_return(inv, {"Pump": 1})  # a draft counts too
        with pytest.raises(ConflictError, match="only 1 of the 2"):
            a_return(inv, {"Pump": 2})

    def test_a_cancelled_return_frees_its_quantity(self, pune):
        inv = invoice(pune, company(pune))
        sr = a_return(inv, {"Pump": 2})
        services.cancel_sales_return(return_id=sr.id, actor_user_id=ACTOR)
        a_return(inv, {"Pump": 2})


class TestReceivingAReturn:
    def test_paid_invoice_stays_paid_gets_the_tag_and_an_open_credit_note(self, pune):
        inv = pay_in_full(invoice(pune, company(pune)))
        assert inv.status == InvoiceStatus.PAID

        sr = receive(a_return(inv, {"Pump": 1}))
        inv.refresh_from_db()
        assert sr.status == SalesReturnStatus.RECEIVED
        assert inv.status == InvoiceStatus.PAID  # payment status untouched
        assert inv.return_status == InvoiceReturnStatus.PARTIALLY_RETURNED

        cn = services.live_credit_note_for_return(sr.id)
        assert cn.total == Decimal("1180.00")  # the invoice's rate + GST, not the typed one
        assert cn.status == CreditNoteStatus.OPEN  # nothing due: refund it
        assert cn.balance_remaining == Decimal("1180.00")

    def test_unpaid_invoice_gets_the_credit_applied_at_once(self, pune):
        inv = invoice(pune, company(pune))
        assert inv.total == Decimal("4130.00")

        sr = receive(a_return(inv, {"Valve": 2}))
        inv.refresh_from_db()
        cn = services.live_credit_note_for_return(sr.id)
        assert cn.total == Decimal("590.00")
        assert cn.status == CreditNoteStatus.CLOSED
        assert inv.status == InvoiceStatus.PARTIALLY_PAID
        assert inv.credits_applied == Decimal("590.00")
        assert inv.balance_due == Decimal("3540.00")

    def test_everything_back_is_returned(self, pune):
        inv = invoice(pune, company(pune))
        receive(a_return(inv, {"Pump": 2, "Filter": 2}))
        inv.refresh_from_db()
        assert inv.return_status == InvoiceReturnStatus.PARTIALLY_RETURNED
        receive(a_return(inv, {"Valve": 2}))
        inv.refresh_from_db()
        assert inv.return_status == InvoiceReturnStatus.RETURNED
        assert inv.status == InvoiceStatus.PAID  # fully settled by credit
        assert inv.balance_due == Decimal("0.00")

    def test_one_credit_note_per_return(self, pune):
        inv = invoice(pune, company(pune))
        draft = a_return(inv, {"Pump": 1})
        with pytest.raises(ConflictError, match="once the returned goods are received"):
            services.create_credit_note(
                territory_id=pune.pk,
                actor_user_id=ACTOR,
                sales_return_id=draft.id,
                items=[{"description": "Pump", "quantity": 1, "rate": "1"}],
            )
        received = receive(draft)
        with pytest.raises(ConflictError, match="already has credit note"):
            services.create_credit_note(
                territory_id=pune.pk,
                actor_user_id=ACTOR,
                sales_return_id=received.id,
                items=[{"description": "Pump", "quantity": 1, "rate": "1"}],
            )


class TestCreditNotes:
    def test_applies_only_to_its_own_customers_invoices(self, pune):
        mine, theirs = company(pune), company(pune)
        paid = pay_in_full(invoice(pune, mine))
        cn = services.live_credit_note_for_return(receive(a_return(paid, {"Pump": 1})).id)
        other = invoice(pune, theirs)
        with pytest.raises(ConflictError, match="another customer"):
            services.apply_credit_to_invoice(
                credit_note_id=cn.id, invoice_id=other.id, amount="100", actor_user_id=ACTOR
            )

        next_one = invoice(pune, mine)
        services.apply_credit_to_invoice(
            credit_note_id=cn.id, invoice_id=next_one.id, amount="1180", actor_user_id=ACTOR
        )
        next_one.refresh_from_db()
        cn.refresh_from_db()
        assert next_one.status == InvoiceStatus.PARTIALLY_PAID
        assert next_one.credits_applied == Decimal("1180.00")
        assert cn.status == CreditNoteStatus.CLOSED

    def test_void_needs_a_reason(self, pune):
        paid = pay_in_full(invoice(pune, company(pune)))
        cn = services.live_credit_note_for_return(receive(a_return(paid, {"Pump": 1})).id)
        with pytest.raises(InvalidInputError):
            services.void_credit_note(credit_note_id=cn.id, actor_user_id=ACTOR)
        services.void_credit_note(credit_note_id=cn.id, actor_user_id=ACTOR, reason="Wrong")
        cn.refresh_from_db()
        assert cn.status == CreditNoteStatus.VOID
