"""
DEALER / AGENT COMMISSIONS (reviewed 2026-12-16, the owner: "is it working fine,
connected and displayed?").

- A commission is PAYABLE once its deal's sales order is invoiced (Q102); until
  then it is Pending and a payout is refused -- the screen used to offer one and
  the service used to take it.
- A payout is never more than is left: refused, no longer quietly cut down.
- Paid in instalments: Partially paid, then Paid.
- A lost deal (rejected quote) owes nothing and leaves the list, unless something
  was already paid on it.
- Accounts Home counts commissions paid in the range and payable now.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from conftest import TEST_TENANT_ALIAS
from products.accounts import selectors as accounts_selectors
from products.accounts.receivables import selectors as receivable_selectors
from products.accounts.receivables import services as receivable_services

# The fixtures `org` / `pune` are shared with the Accounts tests.
from products.accounts.tests.test_returns_credits import org, pune  # noqa: F401
from products.dms.sales.models import Enquiry, Quotation, QuotationStatus
from products.shared.models import Customer
from shared.exceptions import ConflictError, InvalidInputError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

ACTOR = uuid.uuid4()


def a_quote(place, *, commission="1000", status="PAYABLE", quote_status=QuotationStatus.SENT):
    customer = Customer.all_territories.create(
        territory_id=place.pk, name=f"Co {uuid.uuid4().hex[:6]}", billing_state="Maharashtra"
    )
    enquiry = Enquiry.objects.create(
        enquiry_no=f"ENQ/T/{uuid.uuid4().hex[:10]}", territory_id=place.pk, customer=customer
    )
    return Quotation.objects.create(
        enquiry=enquiry,
        title="RO plant",
        quote_no=f"QT/T/{uuid.uuid4().hex[:10]}",
        status=quote_status,
        agent_name="Ravi Agent",
        commission_amount=Decimal(commission),
        commission_status=status,
    )


def pay(quote, amount=None):
    return receivable_services.record_commission_payment(
        quote_id=quote.pk, payment_ref="UTR-1", actor_user_id=ACTOR, amount=amount
    )


class TestPayouts:
    def test_pending_commission_cannot_be_paid(self, pune):  # noqa: F811
        quote = a_quote(pune, status="PENDING")
        with pytest.raises(ConflictError, match="payable once its sales order is invoiced"):
            pay(quote)

    def test_instalments_then_paid(self, pune):  # noqa: F811
        quote = a_quote(pune)
        assert pay(quote, "400").commission_status == "PARTIALLY_PAID"
        assert pay(quote, "600").commission_status == "PAID"
        with pytest.raises(ConflictError, match="already fully paid"):
            pay(quote, "1")

    def test_more_than_is_left_is_refused_not_cut_down(self, pune):  # noqa: F811
        quote = a_quote(pune)
        pay(quote, "700")
        with pytest.raises(InvalidInputError, match=r"Only 300\.00 is left"):
            pay(quote, "500")
        quote.refresh_from_db()
        assert quote.total_commission_paid == Decimal("700.00")


class TestList:
    def test_a_lost_deal_owes_nothing(self, pune):  # noqa: F811
        lost = a_quote(pune, status="PENDING", quote_status=QuotationStatus.REJECTED)
        live = a_quote(pune, status="PENDING")
        listed = {row["reference_id"] for row in receivable_selectors.list_agent_commissions()}
        assert str(live.pk) in listed
        assert str(lost.pk) not in listed

    def test_accounts_home_counts_commissions(self, pune):  # noqa: F811
        a_quote(pune, status="PENDING")  # not payable yet: not counted
        quote = a_quote(pune)
        pay(quote, "250")
        payables = accounts_selectors.accounts_dashboard()["payables"]
        assert payables["commissions_paid"] == Decimal("250.00")
        assert payables["commissions_payable"] == Decimal("750.00")
