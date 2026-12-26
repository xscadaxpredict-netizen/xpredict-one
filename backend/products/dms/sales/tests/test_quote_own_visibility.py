"""
A QUOTE AND A SALES ORDER ARE SEEN BY THEIR OWN PEOPLE TOO (who-sees-what
step 2, piece 2-0, the owner 2026-12-09; closes Q130).

Before this, a quote made from an enquiry was seen ONLY through its enquiry:
handing it to an owner who could not see the enquiry did not let them open it.
Now a quote is seen by its own owner or creator (or somebody above either on
DMS's chart) OR by whoever sees its enquiry; an order likewise, or by whoever
sees its quote.

Two things are pinned besides "who sees it":

- ACTING on a quote needs only the QUOTE in reach -- its owner works it
  without seeing the enquiry; the enquiry is locked, not re-checked.
- THE DEAL STAYS WHOLE: the checks that keep it so (one live order per
  enquiry) read every order of the enquiry, not only the caller's. A quote's
  owner converting while a colleague's order is live on the same enquiry is
  refused, though that order is invisible to them.

The chart (from `test_people_test`): Owner > Sales Manager (Meera) > Sales
Lead (Lata) > Sales Executive (Ravi, Sunil); Service Manager (Kiran) is a
sibling branch under Meera.
"""

from __future__ import annotations

import datetime

import pytest

from conftest import TEST_TENANT_ALIAS
from products.dms.sales import services
from products.dms.sales.models import Quotation, QuotationStatus
from products.dms.sales.tests.test_people_test import (  # noqa: F401 -- fixture
    client_for,
    enquiry_by,
    quote_on,
    tenant_db,
    world,
)
from products.shared.models import SalesOrder
from products.shared.selectors.sales_orders import list_sales_orders
from products.shared.services import sales_orders as order_services
from shared.base_models import people_scope, territory_scope
from shared.exceptions import ConflictError, NotFoundError

pytestmark = [pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])]


def owned_by(record, membership) -> None:
    type(record).all_territories.filter(pk=record.pk).update(owner_user_id=membership.user_id)


def sent(quote) -> None:
    Quotation.all_territories.filter(pk=quote.pk).update(
        status=QuotationStatus.SENT, sent_on=datetime.date.today(), validity_days=30
    )


def quote_ids(w, membership) -> set[str]:
    response = client_for(membership).get(f"/api/v1/orgs/{w.org.slug}/dms/sales/quotations/")
    assert response.status_code == 200
    return {row["id"] for row in response.json()}


def enquiry_ids(w, membership) -> set[str]:
    response = client_for(membership).get(f"/api/v1/orgs/{w.org.slug}/dms/sales/enquiries/")
    return {row["id"] for row in response.json()}


def as_person(membership):
    """The people test as this person (the territory wall open: one dealership)."""
    return people_scope(frozenset({membership.user_id}))


class TestAQuotesOwnPeople:
    def test_its_owner_sees_it_without_seeing_its_enquiry(self, tenant_db):  # noqa: F811
        w = world()
        ravis = enquiry_by(w, w.ravi)
        quote = quote_on(ravis, w.ravi)
        owned_by(quote, w.sunil)

        assert str(ravis.pk) not in enquiry_ids(w, w.sunil)
        assert str(quote.pk) in quote_ids(w, w.sunil)

    def test_the_list_carries_its_enquiry_in_short(self, tenant_db):  # noqa: F811
        w = world()
        ravis = enquiry_by(w, w.ravi)
        quote = quote_on(ravis, w.ravi)
        owned_by(quote, w.sunil)

        response = client_for(w.sunil).get(f"/api/v1/orgs/{w.org.slug}/dms/sales/quotations/")
        row = next(r for r in response.json() if r["id"] == str(quote.pk))
        assert row["enquiry"]["id"] == str(ravis.pk)
        assert row["enquiry"]["enquiry_no"] == ravis.enquiry_no

    def test_those_above_its_owner_see_it_and_a_sibling_branch_does_not(self, tenant_db):  # noqa: F811
        w = world()
        kirans = enquiry_by(w, w.kiran)
        quote = quote_on(kirans, w.kiran)
        owned_by(quote, w.ravi)

        assert str(quote.pk) in quote_ids(w, w.lata)  # above Ravi
        assert str(quote.pk) in quote_ids(w, w.kiran)  # its enquiry is Kiran's
        assert str(quote.pk) not in quote_ids(w, w.sunil)  # a peer, not sharing

    def test_a_stranger_to_the_quote_and_its_enquiry_does_not_see_it(self, tenant_db):  # noqa: F811
        w = world()
        quote = quote_on(enquiry_by(w, w.ravi), w.ravi)
        assert str(quote.pk) not in quote_ids(w, w.sunil)
        assert str(quote.pk) not in quote_ids(w, w.kiran)

    def test_whoever_sees_the_enquiry_still_sees_every_quote_on_it(self, tenant_db):  # noqa: F811
        w = world()
        ravis = enquiry_by(w, w.ravi)
        quote = quote_on(ravis, w.ravi)
        owned_by(quote, w.sunil)
        assert str(quote.pk) in quote_ids(w, w.ravi)
        assert str(quote.pk) in quote_ids(w, w.meera)


class TestActingOnAQuote:
    def test_its_owner_acts_on_it_through_the_enquiry_address(self, tenant_db):  # noqa: F811
        w = world()
        ravis = enquiry_by(w, w.ravi)
        quote = quote_on(ravis, w.ravi)
        owned_by(quote, w.sunil)

        url = (
            f"/api/v1/orgs/{w.org.slug}/dms/sales/enquiries/{ravis.pk}"
            f"/quotations/{quote.pk}/dependencies/"
        )
        assert client_for(w.sunil).get(url).status_code == 200
        assert client_for(w.kiran).get(url).status_code == 404

    def test_its_owner_rejects_it_and_a_stranger_is_not_found(self, tenant_db):  # noqa: F811
        w = world()
        ravis = enquiry_by(w, w.ravi)
        quote = quote_on(ravis, w.ravi)
        owned_by(quote, w.sunil)
        sent(quote)

        with territory_scope(None), as_person(w.kiran), pytest.raises(NotFoundError):
            services.reject_quotation(
                enquiry_id=ravis.pk, quote_id=quote.pk, actor_user_id=w.kiran.user_id
            )
        with territory_scope(None), as_person(w.sunil):
            services.reject_quotation(
                enquiry_id=ravis.pk, quote_id=quote.pk, actor_user_id=w.sunil.user_id
            )
        assert Quotation.all_territories.get(pk=quote.pk).status == QuotationStatus.REJECTED

    def test_the_answer_is_the_quote_when_the_enquiry_is_out_of_sight(self, tenant_db):  # noqa: F811
        w = world()
        ravis = enquiry_by(w, w.ravi)
        quote = quote_on(ravis, w.ravi)
        owned_by(quote, w.sunil)
        sent(quote)
        base = f"/api/v1/orgs/{w.org.slug}/dms/sales/enquiries/{ravis.pk}/quotations/{quote.pk}"

        # Sunil cannot see Ravi's enquiry, so the reply is the quote itself.
        mine = client_for(w.sunil).post(f"{base}/reject/", {"reason": "Too dear"}, format="json")
        assert mine.status_code == 200, mine.json()
        assert mine.json()["id"] == str(quote.pk)
        assert mine.json()["status"] == QuotationStatus.REJECTED
        # Ravi sees it, so his reply is the enquiry, as always.
        reopened = client_for(w.ravi).post(f"{base}/reopen/", format="json")
        assert reopened.status_code == 200, reopened.json()
        assert reopened.json()["id"] == str(ravis.pk)

    def test_its_owner_revises_it_without_seeing_its_enquiry(self, tenant_db):  # noqa: F811
        w = world()
        ravis = enquiry_by(w, w.ravi)
        quote = quote_on(ravis, w.ravi)
        owned_by(quote, w.sunil)
        sent(quote)

        response = client_for(w.sunil).post(
            f"/api/v1/orgs/{w.org.slug}/dms/sales/enquiries/{ravis.pk}"
            f"/quotations/{quote.pk}/revise/",
            {"reason": "Lower price"},
            format="json",
        )
        assert response.status_code == 201, response.json()
        assert response.json()["revised_from_id"] == str(quote.pk)

    def test_a_quote_must_really_be_the_enquirys_it_is_reached_through(self, tenant_db):  # noqa: F811
        w = world()
        sunils_quote = quote_on(enquiry_by(w, w.sunil), w.sunil)
        other = enquiry_by(w, w.sunil)
        url = (
            f"/api/v1/orgs/{w.org.slug}/dms/sales/enquiries/{other.pk}"
            f"/quotations/{sunils_quote.pk}/dependencies/"
        )
        assert client_for(w.sunil).get(url).status_code == 404


class TestTheDealStaysWhole:
    def test_one_live_order_per_enquiry_counts_orders_the_caller_cannot_see(self, tenant_db):  # noqa: F811
        w = world()
        ravis = enquiry_by(w, w.ravi)
        first = quote_on(ravis, w.ravi)
        second = quote_on(ravis, w.ravi)
        sent(first)
        sent(second)
        owned_by(second, w.sunil)
        with territory_scope(None), as_person(w.ravi):
            order = order_services.create_sales_order(
                enquiry_id=ravis.pk, quote_id=first.pk, actor_user_id=w.ravi.user_id
            )
        # Ravi's draft order is out of Sunil's sight...
        with territory_scope(None), as_person(w.sunil):
            assert not list_sales_orders().filter(pk=order.pk).exists()
            # ...and still stops Sunil converting the other quote on the deal.
            with pytest.raises(ConflictError) as refused:
                order_services.create_sales_order(
                    enquiry_id=ravis.pk, quote_id=second.pk, actor_user_id=w.sunil.user_id
                )
        assert refused.value.code == "enquiry_has_order"
        # ...without naming an order Sunil may not see (`_order_named`).
        assert order.order_no not in refused.value.message
        assert "a sales order" in refused.value.message


class TestASalesOrdersOwnPeople:
    def test_its_owner_sees_it_without_its_enquiry_or_quote(self, tenant_db):  # noqa: F811
        w = world()
        ravis = enquiry_by(w, w.ravi)
        quote = quote_on(ravis, w.ravi)
        sent(quote)
        with territory_scope(None), as_person(w.ravi):
            order = order_services.create_sales_order(
                enquiry_id=ravis.pk, quote_id=quote.pk, actor_user_id=w.ravi.user_id
            )
        owned_by(order, w.sunil)

        def order_ids(membership):
            response = client_for(membership).get(
                f"/api/v1/orgs/{w.org.slug}/dms/sales/sales-orders/"
            )
            return {row["id"] for row in response.json()}

        assert str(order.pk) in order_ids(w.sunil)
        assert str(order.pk) in order_ids(w.ravi)  # its enquiry's people
        assert str(order.pk) not in order_ids(w.kiran)
        detail = client_for(w.sunil).get(
            f"/api/v1/orgs/{w.org.slug}/dms/sales/sales-orders/{order.pk}/"
        )
        assert detail.status_code == 200
        assert SalesOrder.all_territories.filter(pk=order.pk).exists()


class TestWorkingOnTheirOwn:
    def test_a_quotes_owner_edits_their_draft(self, tenant_db):  # noqa: F811
        w = world()
        ravis = enquiry_by(w, w.ravi)
        quote = quote_on(ravis, w.ravi)
        owned_by(quote, w.sunil)

        with territory_scope(None), as_person(w.sunil):
            services.save_quotation(
                enquiry_id=ravis.pk,
                actor_user_id=w.sunil.user_id,
                existing_quote_id=quote.pk,
                quote_data={
                    "type": "STANDARD",
                    "title": "RO plant, 20 KLD",
                    "status": "DRAFT",
                    "terms": "Net 30",
                    "from_details": {},
                    "to_details": {},
                    "items": [],
                    "selected_bank_id": None,
                    "amc_type": "",
                    "service_interval": "",
                },
            )
        assert Quotation.all_territories.get(pk=quote.pk).title == "RO plant, 20 KLD"

    def test_an_orders_owner_deletes_their_draft(self, tenant_db):  # noqa: F811
        w = world()
        ravis = enquiry_by(w, w.ravi)
        quote = quote_on(ravis, w.ravi)
        sent(quote)
        with territory_scope(None), as_person(w.ravi):
            order = order_services.create_sales_order(
                enquiry_id=ravis.pk, quote_id=quote.pk, actor_user_id=w.ravi.user_id
            )
        owned_by(order, w.sunil)

        with territory_scope(None), as_person(w.kiran), pytest.raises(NotFoundError):
            order_services.delete_sales_order(order_id=order.pk, actor_user_id=w.kiran.user_id)
        with territory_scope(None), as_person(w.sunil):
            order_services.delete_sales_order(order_id=order.pk, actor_user_id=w.sunil.user_id)
        assert not SalesOrder.all_territories.filter(pk=order.pk).exists()
