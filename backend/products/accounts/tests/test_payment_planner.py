# ruff: noqa: F811 -- the fixtures are imported from test_bills
"""
CREDIT PERIODS, THE PAYMENT PLANNER AND VENDOR RATINGS (the owner, 2026-12-19).

A vendor has a credit period in days (any number); a purchase order copies it; a
bill copies the order's -- else the vendor's -- and is due on bill date + credit
days. The planner lists what is owed, soonest due first, and records the
payments the person chose: ONE PER VENDOR, all or nothing. A vendor's stars are
the average of its ratings (Procurement's), given from a bill or the vendor.
"""

from __future__ import annotations

import datetime
from decimal import Decimal
from typing import ClassVar

import pytest

from conftest import TEST_TENANT_ALIAS
from products.accounts import selectors, services
from products.accounts.exceptions import InvalidPaymentMadeError
from products.accounts.models import BillStatus, PaymentMade
from products.procurement import selectors as procurement_selectors
from products.procurement import services as procurement_services
from products.shared.services import purchase_orders as po_services
from products.shared.services import vendors as vendor_services
from shared.base_models import people_scope, territory_scope
from shared.exceptions import ConflictError, InvalidInputError

from .test_bills import (  # noqa: F401 -- fixtures
    ACTOR,
    everywhere,
    make_bill,
    nashik,
    org,
    person,
    pune,
    url,
)

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]

LINE = {"item_name": "Pump", "quantity": 1, "rate": "1000.00", "gst_rate": "0"}  # 1000


def vendor_with(place, days, *, name=None, priority="NORMAL"):
    with territory_scope(None), people_scope(None):
        return vendor_services.create_vendor(
            territory_id=place.pk,
            actor_user_id=ACTOR,
            data={"name": name or f"V{days}", "credit_days": days, "payment_priority": priority},
        )


def bill_for(place, vendor, bill_date, no="B-1", **extra):
    return make_bill(
        place,
        vendor_id=vendor.pk,
        vendor_bill_no=no,
        bill_date=bill_date,
        items=[LINE],
        **extra,
    )


@pytest.mark.usefixtures("everywhere")
class TestCreditDays:
    def test_vendor_days_and_presets_stay_in_step(self, pune):
        v = vendor_with(pune, 20)
        assert (v.credit_days, v.payment_terms) == (20, "")
        v = vendor_with(pune, 30, name="Thirty")
        assert v.payment_terms == "NET_30"
        v = vendor_services.update_vendor(vendor_id=v.pk, data={"payment_terms": "NET_15"})
        assert v.credit_days == 15
        v = vendor_services.update_vendor(vendor_id=v.pk, data={"credit_days": 25})
        assert (v.credit_days, v.payment_terms) == (25, "")

    def test_order_copies_the_vendor_and_may_change_it(self, pune):
        v = vendor_with(pune, 20)
        po = po_services.create_purchase_order(
            territory_id=pune.pk,
            actor_user_id=ACTOR,
            data={"vendor_id": v.pk, "items": [LINE]},
            send_now=True,
        )
        assert po.credit_days == 20
        own = po_services.create_purchase_order(
            territory_id=pune.pk,
            actor_user_id=ACTOR,
            data={"vendor_id": v.pk, "items": [LINE], "credit_days": 10},
        )
        assert own.credit_days == 10

    def test_bill_is_due_on_bill_date_plus_the_orders_credit(self, pune):
        v = vendor_with(pune, 45)
        po = po_services.create_purchase_order(
            territory_id=pune.pk,
            actor_user_id=ACTOR,
            data={"vendor_id": v.pk, "items": [LINE], "credit_days": 20},
            send_now=True,
        )
        bill = make_bill(
            pune, purchase_order_id=po.pk, vendor_bill_no="X", bill_date=datetime.date(2026, 12, 1)
        )
        assert (bill.credit_days, bill.due_date) == (20, datetime.date(2026, 12, 21))

    def test_standalone_bill_takes_the_vendors_credit(self, pune):
        bill = bill_for(pune, vendor_with(pune, 30), datetime.date(2026, 11, 25))
        assert (bill.credit_days, bill.due_date) == (30, datetime.date(2026, 12, 25))

    def test_no_credit_set_is_due_on_receipt(self, pune):
        v = vendor_with(pune, None)
        bill = bill_for(pune, v, datetime.date(2026, 12, 1))
        assert (bill.credit_days, bill.due_date) == (0, datetime.date(2026, 12, 1))

    def test_known_credit_wins_over_anything_typed(self, pune):
        # The vendor's 30 days are filled in like its other details.
        v = vendor_with(pune, 30)
        bill = bill_for(pune, v, datetime.date(2026, 12, 1), "K1", credit_days=7)
        assert (bill.credit_days, bill.due_date) == (30, datetime.date(2026, 12, 31))

    def test_typed_days_or_due_date_only_when_none_is_known(self, pune):
        v = vendor_with(pune, None)
        b1 = bill_for(pune, v, datetime.date(2026, 12, 1), "T1", credit_days=7)
        assert b1.due_date == datetime.date(2026, 12, 8)
        b2 = bill_for(
            pune, v, datetime.date(2026, 12, 1), "T2", due_date=datetime.date(2026, 12, 26)
        )
        assert b2.credit_days == 25
        with pytest.raises(InvalidInputError, match="before the bill date"):
            bill_for(pune, v, datetime.date(2026, 12, 1), "T3", due_date=datetime.date(2026, 11, 1))


@pytest.mark.usefixtures("everywhere")
class TestPlanner:
    def test_soonest_due_first_not_first_bought(self, pune):
        # The owner's example: C bought first (45 days), A bought last (20 days).
        a, b, c = (
            vendor_with(pune, 20, name="A"),
            vendor_with(pune, 30, name="B"),
            vendor_with(pune, 45, name="C"),
        )
        bill_for(pune, c, datetime.date(2026, 11, 15), "C1")
        bill_for(pune, b, datetime.date(2026, 11, 25), "B1")
        bill_for(pune, a, datetime.date(2026, 12, 1), "A1")
        rows = selectors.payables_planner()
        assert [r["vendor_name"] for r in rows] == ["A", "B", "C"]
        assert [r["due_date"] for r in rows] == [
            datetime.date(2026, 12, 21),
            datetime.date(2026, 12, 25),
            datetime.date(2026, 12, 30),
        ]

    def test_paid_and_void_bills_are_not_listed(self, pune):
        v = vendor_with(pune, 10)
        paid = bill_for(pune, v, datetime.date(2026, 12, 1), "P")
        services.record_payments_batch(
            actor_user_id=ACTOR,
            paid_through="CASH",
            mode="CASH",
            allocations=[{"bill_id": paid.pk, "amount": "1000.00"}],
        )
        void = bill_for(pune, v, datetime.date(2026, 12, 1), "V")
        services.void_bill(bill_id=void.pk, actor_user_id=ACTOR)
        assert selectors.payables_planner() == []


@pytest.mark.usefixtures("everywhere")
class TestBatchPayments:
    def test_one_payment_per_vendor(self, pune):
        a, b = vendor_with(pune, 20, name="A"), vendor_with(pune, 30, name="B")
        a1 = bill_for(pune, a, datetime.date(2026, 12, 1), "A1")
        a2 = bill_for(pune, a, datetime.date(2026, 12, 2), "A2")
        b1 = bill_for(pune, b, datetime.date(2026, 12, 1), "B1")
        payments = services.record_payments_batch(
            actor_user_id=ACTOR,
            paid_through="CASH",
            mode="CASH",
            allocations=[
                {"bill_id": a1.pk, "amount": "1000.00"},
                {"bill_id": b1.pk, "amount": "400.00"},
                {"bill_id": a2.pk, "amount": "250.00"},
            ],
        )
        assert {(p.vendor_id, p.amount) for p in payments} == {
            (a.pk, Decimal("1250.00")),
            (b.pk, Decimal("400.00")),
        }
        for bill, status in (
            (a1, BillStatus.PAID),
            (a2, BillStatus.PARTIALLY_PAID),
            (b1, BillStatus.PARTIALLY_PAID),
        ):
            bill.refresh_from_db()
            assert bill.status == status

    def test_all_or_nothing(self, pune):
        a, b = vendor_with(pune, 20, name="A"), vendor_with(pune, 30, name="B")
        a1 = bill_for(pune, a, datetime.date(2026, 12, 1), "A1")
        b1 = bill_for(pune, b, datetime.date(2026, 12, 1), "B1")
        with pytest.raises(InvalidPaymentMadeError, match="balance due"):
            services.record_payments_batch(
                actor_user_id=ACTOR,
                paid_through="CASH",
                mode="CASH",
                allocations=[
                    {"bill_id": a1.pk, "amount": "1000.00"},
                    {"bill_id": b1.pk, "amount": "5000.00"},
                ],
            )
        assert PaymentMade.objects.count() == 0
        a1.refresh_from_db()
        assert a1.status == BillStatus.OPEN

    def test_nothing_ticked_is_refused(self, pune):
        with pytest.raises(InvalidPaymentMadeError):
            services.record_payments_batch(actor_user_id=ACTOR, allocations=[])


@pytest.mark.usefixtures("everywhere")
class TestRatings:
    SCORES: ClassVar[dict] = {"quality": 5, "delivery": 4, "price": 4, "service": 5}

    def test_rating_from_a_bill_once_then_edited(self, pune):
        v = vendor_with(pune, 20)
        bill = bill_for(pune, v, datetime.date(2026, 12, 1))
        r = procurement_services.rate_vendor(
            actor_user_id=ACTOR, bill_id=bill.pk, scores=self.SCORES
        )
        assert (r.vendor_id, r.overall, r.territory_id) == (v.pk, Decimal("4.50"), pune.pk)
        again = procurement_services.rate_vendor(
            actor_user_id=ACTOR, bill_id=bill.pk, scores=dict.fromkeys(self.SCORES, 3)
        )
        assert again.pk == r.pk and again.overall == Decimal("3.00")

    def test_stars_are_the_average(self, pune):
        v = vendor_with(pune, 20)
        procurement_services.rate_vendor(
            actor_user_id=ACTOR, vendor_id=v.pk, scores=dict.fromkeys(self.SCORES, 5)
        )
        procurement_services.rate_vendor(
            actor_user_id=ACTOR, vendor_id=v.pk, scores=dict.fromkeys(self.SCORES, 2)
        )
        assert procurement_selectors.rating_summary([v.pk])[str(v.pk)] == {
            "rating": 3.5,
            "rating_count": 2,
        }

    def test_scores_must_be_1_to_5_and_void_bills_cannot_be_rated(self, pune):
        v = vendor_with(pune, 20)
        with pytest.raises(InvalidInputError):
            procurement_services.rate_vendor(
                actor_user_id=ACTOR, vendor_id=v.pk, scores={**self.SCORES, "price": 6}
            )
        bill = bill_for(pune, v, datetime.date(2026, 12, 1))
        services.void_bill(bill_id=bill.pk, actor_user_id=ACTOR)
        with pytest.raises(ConflictError):
            procurement_services.rate_vendor(
                actor_user_id=ACTOR, bill_id=bill.pk, scores=self.SCORES
            )


class TestApi:
    def test_planner_batch_and_rating_endpoints(self, org, pune):
        client = person(org, pune)
        v = vendor_with(pune, 20, name="Api vendor")
        bill = bill_for(pune, v, datetime.date(2026, 12, 1))

        rows = client.get(url(org, "payables/planner/")).json()
        assert [r["bill_id"] for r in rows] == [str(bill.pk)]
        assert rows[0]["credit_days"] == 20 and rows[0]["vendor_rating_count"] == 0

        rated = client.put(url(org, f"bills/{bill.pk}/rating/"), self_scores(), format="json")
        assert rated.status_code == 200
        assert client.get(url(org, "payables/planner/")).json()[0]["vendor_rating"] == 4.5

        made = client.post(
            url(org, "payments-made/batch/"),
            {
                "paid_through": "CASH",
                "mode": "CASH",
                "allocations": [{"bill_id": str(bill.pk), "amount": "1000.00"}],
            },
            format="json",
        )
        assert made.status_code == 201
        assert client.get(url(org, "payables/planner/")).json() == []

    def test_another_dealers_bill_is_not_planned_or_rated(self, org, pune, nashik):
        client = person(org, pune)
        theirs = bill_for(nashik, vendor_with(nashik, 20), datetime.date(2026, 12, 1))
        assert client.get(url(org, "payables/planner/")).json() == []
        assert (
            client.put(
                url(org, f"bills/{theirs.pk}/rating/"), self_scores(), format="json"
            ).status_code
            == 404
        )


def self_scores():
    return {"quality": 5, "delivery": 4, "price": 4, "service": 5, "comment": ""}
