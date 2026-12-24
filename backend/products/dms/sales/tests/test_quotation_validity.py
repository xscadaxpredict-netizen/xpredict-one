"""
QUOTE VALIDITY (the owner, 2026-11-30).

- A quote's term is Net 15 / 30 / 45 / 90 (default 30), chosen on the form.
- Its validity counts from the day it is SENT: Save and Send stores `sent_on`
  and `valid_until` (sent_on + the term). A draft has neither.
- "Expired" is never stored: a Sent quote is expired once India's today is
  after `valid_until`, worked out by the server on every read.
- An expired quote is not converted to a sales order; Revise it (the revision
  copies the term and gets fresh dates when it is sent).
- Marking a rejected quote sent again keeps its dates.
"""

from __future__ import annotations

import datetime

import pytest
from rest_framework.exceptions import ValidationError

from conftest import TEST_TENANT_ALIAS
from products.dms.sales import models as sales_models
from products.dms.sales import services
from products.dms.sales.api.serializers import QuotationCreateSerializer, QuotationReadSerializer
from products.dms.sales.models import QuotationStatus
from products.dms.sales.tests.test_quotation_revisions import delhi  # noqa: F401 -- the fixture
from products.dms.sales.tests.test_sales_order_flow import ACTOR, fresh, new_enquiry, save_quote
from products.shared.services import sales_orders as order_services
from shared.exceptions import ConflictError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

DEC_1 = datetime.date(2026, 12, 1)


@pytest.fixture
def today(monkeypatch):
    """India's today, pinned: `set(date)` moves it."""
    current = {"day": DEC_1}

    def pinned() -> datetime.date:
        return current["day"]

    monkeypatch.setattr(sales_models, "quote_today", pinned)
    monkeypatch.setattr(services, "quote_today", pinned)

    class Clock:
        def set(self, day: datetime.date) -> None:
            current["day"] = day

    return Clock()


class TestSending:
    def test_a_draft_has_no_dates(self, delhi, today):  # noqa: F811
        quote = save_quote(new_enquiry(delhi), status="DRAFT")
        assert quote.validity_days == 30
        assert (quote.sent_on, quote.valid_until) == (None, None)
        assert quote.days_left() is None
        assert quote.is_expired is False

    @pytest.mark.parametrize("days", [15, 30, 45, 90])
    def test_sending_starts_the_validity(self, delhi, today, days):  # noqa: F811
        quote = save_quote(new_enquiry(delhi), validity_days=days)
        assert quote.sent_on == DEC_1
        assert quote.valid_until == DEC_1 + datetime.timedelta(days=days)

    def test_counts_from_the_day_it_is_sent_not_the_day_the_draft_started(
        self, delhi, today  # noqa: F811
    ):
        enquiry = new_enquiry(delhi)
        draft = save_quote(enquiry, status="DRAFT", validity_days=15)
        today.set(datetime.date(2026, 12, 10))
        sent = save_quote(enquiry, quote=draft, validity_days=15)
        assert sent.sent_on == datetime.date(2026, 12, 10)
        assert sent.valid_until == datetime.date(2026, 12, 25)

    def test_only_the_four_terms_are_accepted(self):
        payload = {
            "title": "x",
            "type": "STANDARD",
            "status": "DRAFT",
            "from_details": {},
            "to_details": {},
            "selected_bank_id": "00000000-0000-0000-0000-000000000001",
            "items": [],
            "validity_days": 60,
        }
        serializer = QuotationCreateSerializer(data=payload)
        with pytest.raises(ValidationError):
            serializer.is_valid(raise_exception=True)


class TestExpiry:
    def test_a_sent_quote_expires_the_day_after_its_last_valid_day(self, delhi, today):  # noqa: F811
        quote = save_quote(new_enquiry(delhi), validity_days=15)  # valid until 16 Dec

        today.set(datetime.date(2026, 12, 16))
        assert (quote.days_left(), quote.is_expired) == (0, False)
        today.set(datetime.date(2026, 12, 17))
        assert (quote.days_left(), quote.is_expired) == (-1, True)
        # Never stored: the status is still Sent.
        fresh(quote)
        assert quote.status == QuotationStatus.SENT

    def test_the_api_says_how_many_days_are_left(self, delhi, today):  # noqa: F811
        quote = save_quote(new_enquiry(delhi), validity_days=15)
        today.set(datetime.date(2026, 12, 10))
        body = QuotationReadSerializer(quote).data
        assert body["date"] == "2026-12-01"
        assert body["valid_until"] == "2026-12-16"
        assert (body["validity_days"], body["days_left"], body["is_expired"]) == (15, 6, False)

        today.set(datetime.date(2027, 1, 1))
        body = QuotationReadSerializer(quote).data
        assert (body["days_left"], body["is_expired"]) == (-16, True)

    def test_only_a_sent_quote_expires(self, delhi, today):  # noqa: F811
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry, validity_days=15)
        services.reject_quotation(enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR)
        fresh(quote)
        today.set(datetime.date(2027, 6, 1))
        assert quote.is_expired is False
        assert quote.days_left() is None

    def test_an_expired_quote_is_not_converted(self, delhi, today):  # noqa: F811
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry, validity_days=15)
        today.set(datetime.date(2026, 12, 17))
        with pytest.raises(ConflictError) as refused:
            order_services.create_sales_order(
                enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
            )
        assert refused.value.code == "quote_expired"

    def test_on_its_last_day_it_is_still_converted(self, delhi, today):  # noqa: F811
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry, validity_days=15)
        today.set(datetime.date(2026, 12, 16))
        order = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )
        assert order.quotation_id == quote.id

    def test_a_draft_order_made_in_time_may_still_be_confirmed(self, delhi, today):  # noqa: F811
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry, validity_days=15)
        order = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )
        today.set(datetime.date(2027, 1, 5))
        order_services.confirm_sales_order(order_id=order.id, actor_user_id=ACTOR)
        fresh(order)
        assert order.status == "CONFIRMED"


class TestRevisionsAndReopening:
    def test_a_revision_copies_the_term_and_gets_fresh_dates_when_sent(self, delhi, today):  # noqa: F811
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry, validity_days=45)
        today.set(datetime.date(2027, 2, 1))
        assert quote.is_expired

        revision = services.revise_quotation(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR, reason="Expired"
        )
        assert revision.validity_days == 45
        assert (revision.sent_on, revision.valid_until) == (None, None)

        sent = save_quote(enquiry, quote=revision, validity_days=45)
        assert sent.sent_on == datetime.date(2027, 2, 1)
        assert sent.valid_until == datetime.date(2027, 3, 18)
        assert sent.is_expired is False

    def test_marking_a_rejected_quote_sent_again_keeps_its_dates(self, delhi, today):  # noqa: F811
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry, validity_days=15)
        services.reject_quotation(enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR)
        today.set(datetime.date(2026, 12, 20))
        services.reopen_quotation(enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR)
        fresh(quote)
        assert (quote.sent_on, quote.valid_until) == (DEC_1, datetime.date(2026, 12, 16))
        assert quote.is_expired
