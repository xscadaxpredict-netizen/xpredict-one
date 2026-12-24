"""
EVERY ANGLE OF RETURNS, CREDIT NOTES, REFUNDS AND ADJUSTMENTS (the owner,
2026-12-16: "go through all possible test cases"), plus the Accounts dashboard
and a company's statement (passbook).

The rules, as built:
- A PAID invoice's return raises an OPEN credit note for the whole amount; an
  invoice with something due has the credit applied to it at once, up to what
  is due -- the rest stays Open.
- What is left on a note is ADJUSTED against the same customer's other unpaid
  invoices or REFUNDED (bank / cash); each use is a line in its history, and
  the note closes at 0.
- A use can never be more than is left, never more than the invoice owes,
  never dated before the note, never on a paid / void invoice, never on
  another customer's invoice (by record, or by name for a name-only buyer).
- An invoice is never credited for more than its total, and a void one never.
"""

# The fixtures `org` / `pune` are shared from test_returns_credits.
# ruff: noqa: F811

from __future__ import annotations

import datetime
import uuid
from decimal import Decimal

import pytest

from conftest import TEST_TENANT_ALIAS
from products.accounts import selectors, services
from products.accounts.models import (
    CreditNoteApplicationKind,
    CreditNoteStatus,
    DepositKind,
    InvoiceStatus,
    PaymentMode,
    PaymentStatus,
)
from products.accounts.receivables import services as receivable_services
from products.accounts.tests.test_returns_credits import (  # noqa: F401 -- fixtures
    ACTOR,
    a_return,
    company,
    invoice,
    org,
    pay_in_full,
    pune,
    receive,
)
from products.shared.services import sales_orders as order_services
from shared.exceptions import ConflictError, InvalidInputError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

D = Decimal
TODAY = datetime.date.today()


def open_credit(place, comp=None):
    """A paid invoice (4130) with one Pump back: an Open credit note of 1180."""
    comp = comp or company(place)
    paid = pay_in_full(invoice(place, comp))
    sr = receive(a_return(paid, {"Pump": 1}))
    return comp, paid, services.live_credit_note_for_return(sr.id)


def apply(cn, inv, amount, **kw):
    return services.apply_credit_to_invoice(
        credit_note_id=cn.id, invoice_id=inv.id, amount=amount, actor_user_id=ACTOR, **kw
    )


def refund(cn, amount, **kw):
    return services.refund_credit_note(
        credit_note_id=cn.id, amount=amount, payment_mode="CASH", actor_user_id=ACTOR, **kw
    )


def pay(inv, amount, day=None):
    return receivable_services.record_payment(
        actor_user_id=ACTOR,
        amount=amount,
        mode=PaymentMode.CASH,
        deposit_kind=DepositKind.CASH,
        payment_date=day,
        allocations=[{"invoice_id": inv.id, "amount": amount}],
    )


class TestPaidInvoice:
    def test_a_paid_invoice_gets_an_open_credit_note(self, pune):
        _, paid, cn = open_credit(pune)
        paid.refresh_from_db()
        assert paid.status == InvoiceStatus.PAID
        assert paid.credits_applied == D("0.00")
        assert (cn.status, cn.total, cn.balance_remaining) == (
            CreditNoteStatus.OPEN,
            D("1180.00"),
            D("1180.00"),
        )

    def test_split_between_another_invoice_and_a_refund_then_closed(self, pune):
        comp, _, cn = open_credit(pune)
        nxt = invoice(pune, comp)
        apply(cn, nxt, "700")
        cn.refresh_from_db()
        assert (cn.status, cn.credits_used, cn.balance_remaining) == (
            CreditNoteStatus.OPEN,
            D("700.00"),
            D("480.00"),
        )
        refund(cn, "480", reference_no="UTR123")
        cn.refresh_from_db()
        assert cn.status == CreditNoteStatus.CLOSED
        assert cn.balance_remaining == D("0.00")
        kinds = sorted(a.kind for a in cn.applications.all())
        assert kinds == [CreditNoteApplicationKind.INVOICE_CREDIT, CreditNoteApplicationKind.REFUND]

        nxt.refresh_from_db()
        assert nxt.status == InvoiceStatus.PARTIALLY_PAID
        assert nxt.balance_due == D("3430.00")

        with pytest.raises(ConflictError, match="Only open"):
            refund(cn, "1")
        with pytest.raises(ConflictError, match="Only open"):
            services.void_credit_note(credit_note_id=cn.id, actor_user_id=ACTOR, reason="x")


class TestLimits:
    def test_never_more_than_is_left_or_than_the_invoice_owes(self, pune):
        comp, _, cn = open_credit(pune)
        with pytest.raises(InvalidInputError, match="remaining balance"):
            refund(cn, "1180.01")
        small = invoice(pune, comp)
        pay(small, D("3630"))  # 500 left on it
        with pytest.raises(InvalidInputError, match="balance due"):
            apply(cn, small, "600")
        with pytest.raises(InvalidInputError, match="greater than zero"):
            apply(cn, small, "0")

    def test_not_on_a_paid_or_void_invoice(self, pune):
        comp, paid, cn = open_credit(pune)
        with pytest.raises(ConflictError, match="paid or voided"):
            apply(cn, paid, "10")
        other = invoice(pune, comp)
        receivable_services.void_invoice(invoice_id=other.id, actor_user_id=ACTOR, reason="Typo")
        with pytest.raises(ConflictError, match="paid or voided"):
            apply(cn, other, "10")

    def test_never_dated_before_the_credit_note(self, pune):
        comp, _, cn = open_credit(pune)
        before = cn.credit_date - datetime.timedelta(days=1)
        with pytest.raises(InvalidInputError, match="earlier date"):
            refund(cn, "10", applied_date=before)
        with pytest.raises(InvalidInputError, match="earlier date"):
            apply(cn, invoice(pune, comp), "10", applied_date=before)

    def test_a_used_note_cannot_be_voided(self, pune):
        _, _, cn = open_credit(pune)
        refund(cn, "100")
        with pytest.raises(ConflictError, match="already been applied or refunded"):
            services.void_credit_note(credit_note_id=cn.id, actor_user_id=ACTOR, reason="x")


class TestWhoseInvoice:
    def test_a_name_only_note_fits_only_that_name(self, pune):
        """Found 2026-12-16: a note with no customer record fitted ANY invoice."""
        comp = company(pune, name="Asha Traders")
        inv = invoice(pune, comp)
        cn = services.create_credit_note(
            territory_id=pune.pk,
            actor_user_id=ACTOR,
            buyer_name="Walk-in Ravi",
            items=[{"description": "Goodwill", "quantity": 1, "rate": "100", "gst_rate": "0"}],
        )
        with pytest.raises(ConflictError, match="another customer"):
            apply(cn, inv, "50")


class TestCreditingAnInvoice:
    def test_never_more_than_the_invoice_total(self, pune):
        inv = invoice(pune, company(pune))  # 4130
        services.create_credit_note(
            territory_id=pune.pk,
            actor_user_id=ACTOR,
            invoice_id=inv.id,
            items=[{"description": "Discount", "quantity": 1, "rate": "4000", "gst_rate": "0"}],
        )
        with pytest.raises(ConflictError, match="at most 130"):
            services.create_credit_note(
                territory_id=pune.pk,
                actor_user_id=ACTOR,
                invoice_id=inv.id,
                items=[{"description": "More", "quantity": 1, "rate": "200", "gst_rate": "0"}],
            )

    def test_a_void_invoice_is_never_credited(self, pune):
        inv = invoice(pune, company(pune))
        receivable_services.void_invoice(invoice_id=inv.id, actor_user_id=ACTOR, reason="Typo")
        with pytest.raises(ConflictError, match="void invoice"):
            services.create_credit_note(
                territory_id=pune.pk,
                actor_user_id=ACTOR,
                invoice_id=inv.id,
                items=[{"description": "X", "quantity": 1, "rate": "10", "gst_rate": "0"}],
            )

    def test_a_draft_return_on_an_invoice_voided_since_cannot_be_received(self, pune):
        inv = invoice(pune, company(pune))
        sr = a_return(inv, {"Pump": 1})
        receivable_services.void_invoice(invoice_id=inv.id, actor_user_id=ACTOR, reason="Typo")
        with pytest.raises(ConflictError, match="void invoice"):
            services.receive_sales_return(return_id=sr.id, actor_user_id=ACTOR)
        assert services.live_credit_note_for_return(sr.id) is None


class TestPartlyPaidInvoice:
    def test_credit_bigger_than_what_is_due_leaves_the_rest_open(self, pune):
        inv = invoice(pune, company(pune))  # 4130
        pay(inv, D("3630"))  # 500 due
        sr = receive(a_return(inv, {"Pump": 1}))  # 1180 back
        cn = services.live_credit_note_for_return(sr.id)
        inv.refresh_from_db()
        assert inv.status == InvoiceStatus.PAID
        assert inv.credits_applied == D("500.00")
        assert (cn.status, cn.balance_remaining) == (CreditNoteStatus.OPEN, D("680.00"))

    def test_voiding_the_payment_keeps_the_credit(self, pune):
        inv = invoice(pune, company(pune))
        payment = pay(inv, D("1000"))
        receive(a_return(inv, {"Valve": 2}))  # 590 credited
        receivable_services.void_payment(
            payment_id=payment.id, actor_user_id=ACTOR, reason="Bounced"
        )
        inv.refresh_from_db()
        assert inv.amount_paid == D("590.00")
        assert inv.status == InvoiceStatus.PARTIALLY_PAID
        assert inv.balance_due == D("3540.00")
        payment.refresh_from_db()
        assert payment.status == PaymentStatus.VOID


class TestDashboard:
    def test_company_wise_totals(self, pune):
        a = company(pune, name="Asha Traders")
        b = company(pune, name="Bala Agencies")
        _, _, cn = open_credit(pune, a)  # A: 4130 invoiced + paid, 1180 credit
        refund(cn, "180")
        inv_b = invoice(pune, b)
        pay(inv_b, D("1000"))
        voided = invoice(pune, b)
        receivable_services.void_invoice(invoice_id=voided.id, actor_user_id=ACTOR, reason="Typo")

        data = selectors.accounts_dashboard()
        r = data["receivables"]
        assert r["invoiced"] == D("8260.00")  # the void one counts for nothing
        assert r["received"] == D("5130.00")
        assert r["due"] == D("3130.00")
        assert r["credit_notes"] == D("1180.00")
        assert r["refunded"] == D("180.00")
        assert r["unused_credit"] == D("1000.00")
        assert r["returns_count"] == 1

        rows = {row["name"]: row for row in data["customers"]}
        assert rows["Bala Agencies"]["due"] == D("3130.00")
        assert rows["Asha Traders"]["balance"] == D("-1000.00")  # we owe them 1000
        assert data["customers"][0]["name"] == "Bala Agencies"  # most due first

        only_a = selectors.accounts_dashboard(customer=str(a.id))
        assert [row["name"] for row in only_a["customers"]] == ["Asha Traders"]

    def test_date_range(self, pune):
        comp = company(pune)
        old = receivable_services.create_invoice(
            actor_user_id=ACTOR,
            territory_id=pune.pk,
            company_id=comp.id,
            invoice_date=TODAY - datetime.timedelta(days=40),
            lines=[
                {"description": "Old", "base_price": 100, "margin": 0, "gst_rate": 0, "quantity": 1}
            ],
        )
        invoice(pune, comp)
        data = selectors.accounts_dashboard(date_from=TODAY - datetime.timedelta(days=7))
        assert data["receivables"]["invoiced"] == D("4130.00")
        data = selectors.accounts_dashboard(date_to=old.invoice_date)
        assert data["receivables"]["invoiced"] == D("100.00")


class TestStatement:
    def test_passbook_running_balance(self, pune):
        comp, _paid, cn = open_credit(pune)  # +4130 invoice, -4130 payment, -1180 credit
        nxt = invoice(pune, comp)  # +4130
        apply(cn, nxt, "1000")  # adjustment: moves nothing
        refund(cn, "180")  # +180 paid back

        st = selectors.customer_statement(customer=str(comp.id))
        kinds = [e["kind"] for e in st["entries"]]
        assert kinds.count("invoice") == 2
        assert "adjustment" in kinds and "refund" in kinds and "return" in kinds
        assert st["opening_balance"] == D("0.00")
        # 4130 + 4130 - 4130 - 1180 + 180 = 3130, and the second invoice owes 3130.
        assert st["closing_balance"] == D("3130.00")
        assert st["entries"][-1]["balance"] == st["closing_balance"]
        nxt.refresh_from_db()
        assert nxt.balance_due == D("3130.00")
        adj = next(e for e in st["entries"] if e["kind"] == "adjustment")
        assert (adj["debit"], adj["credit"], adj["amount"]) == (D("0.00"), D("0.00"), D("1000"))

    def test_balance_brought_forward(self, pune):
        comp = company(pune)
        receivable_services.create_invoice(
            actor_user_id=ACTOR,
            territory_id=pune.pk,
            company_id=comp.id,
            invoice_date=TODAY - datetime.timedelta(days=40),
            lines=[
                {"description": "Old", "base_price": 100, "margin": 0, "gst_rate": 0, "quantity": 1}
            ],
        )
        invoice(pune, comp)
        st = selectors.customer_statement(
            customer=str(comp.id), date_from=TODAY - datetime.timedelta(days=7)
        )
        assert st["opening_balance"] == D("100.00")
        assert [e["kind"] for e in st["entries"]] == ["invoice"]
        assert st["closing_balance"] == D("4230.00")

    def test_unknown_customer_is_empty(self, pune):
        st = selectors.customer_statement(customer=str(uuid.uuid4()))
        assert st["entries"] == [] and st["closing_balance"] == D("0.00")


class TestOrderAndInvoice:
    def test_an_invoice_of_another_order_is_refused(self, pune):
        """The owner, 2026-12-16: a return names an order and an invoice only when they agree."""
        comp = company(pune)
        inv = invoice(pune, comp)  # standalone: no order
        other = order_services.create_direct_sales_order(
            customer_id=comp.id,
            actor_user_id=ACTOR,
            items=[
                {
                    "description": "Plant",
                    "base_price": 1000,
                    "margin": 0,
                    "gst_rate": 18,
                    "quantity": 1,
                }
            ],
        )
        line = inv.items.first()
        with pytest.raises(ConflictError, match="not an invoice of"):
            services.create_sales_return(
                territory_id=pune.pk,
                actor_user_id=ACTOR,
                invoice_id=inv.id,
                sales_order_id=other.id,
                items=[
                    {"invoice_item_id": line.id, "description": line.description, "quantity": 1}
                ],
            )
