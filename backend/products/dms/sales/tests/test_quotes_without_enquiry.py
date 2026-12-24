"""
A QUOTE MAY BE MADE WITHOUT AN ENQUIRY (the owner, 2026-12-02, Zoho's way).

- Made from an enquiry, a quote is tied to it: the enquiry's customer, contact
  and number (as before). Made on its own, it names its CUSTOMER (required),
  maybe one of their contact persons, and a reference typed freely.
- It lives where its customer lives, numbered in that territory's sequence,
  and its history hangs off the customer.
- Save, send, revise, reject, mark as sent and delete work on it, and Convert
  makes a sales order with no enquiry either (step B): for the quote's
  customer, one live order per quote; a standard one is confirmed with no
  site; an AMC one must cover one of the customer's sites.
- Seen by the same walls as an enquiry: inside the caller's territories AND
  made by them or somebody below them on DMS's chart.
"""

from __future__ import annotations

import datetime
import uuid

import pytest

from conftest import TEST_TENANT_ALIAS, a_customer
from products.dms.sales import selectors, services
from products.dms.sales.models import Quotation, QuotationStatus
from products.dms.sales.tests.test_sales_order_flow import (
    ACTOR,
    FY,
    LINE,
    an_amc_type,
    delhi,  # noqa: F401 -- a fixture
    fresh,
    new_enquiry,
    save_quote,
)
from products.dms.sales.tests.test_sales_permissions import (
    base,
    org,  # noqa: F401 -- a fixture
    person,
    quote_payload,
    tenant_db,  # noqa: F401 -- a fixture
)
from products.shared.exceptions import ItemNotForThisTerritoryError
from products.shared.models import (
    Contact,
    Customer,
    ProductCatalog,
    QuoteType,
    SalesDocument,
    SalesOrder,
    SalesOrderStatus,
    SalesStatusChange,
)
from products.shared.services import sales_orders as order_services
from shared.base_models import (
    NOT_SET,
    ItemPlace,
    PeopleScopeMissingError,
    item_scope,
    people_scope,
    visible_people,
)
from shared.exceptions import ConflictError, InvalidInputError, NotFoundError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


def loose_quote(customer, status="SENT", quote=None, actor=ACTOR, **extra) -> Quotation:
    """A quote with no enquiry, saved (and by default sent) for `customer`."""
    return services.save_quotation(
        enquiry_id=None,
        actor_user_id=actor,
        existing_quote_id=quote.id if quote else None,
        quote_data={
            "customer_id": customer.id if customer else None,
            "type": QuoteType.STANDARD,
            "title": "Loose quote",
            "status": status,
            "terms": "",
            "from_details": {},
            "to_details": {},
            "items": [dict(LINE)],
            "selected_bank_id": None,
            **extra,
        },
    )


class TestSaving:
    def test_is_for_the_customer_named_and_lives_where_they_live(self, delhi):  # noqa: F811
        customer = a_customer(delhi.pk, name="Sri Water")

        quote = loose_quote(customer, reference_no="PO-77")

        fresh(quote)
        assert quote.enquiry_id is None
        assert quote.customer_id == customer.id
        assert quote.territory_id == customer.territory_id
        assert quote.reference_no == "PO-77"
        assert quote.to_company_name == "Sri Water"
        assert quote.quote_no == f"QT/DLM/{FY}/0001"
        assert quote.status == QuotationStatus.SENT

    def test_needs_a_customer(self, delhi):  # noqa: F811
        with pytest.raises(InvalidInputError):
            loose_quote(None)
        assert not Quotation.objects.exists()

    def test_a_contact_person_must_be_the_customers(self, delhi):  # noqa: F811
        customer = a_customer(delhi.pk, name="Sri Water")
        other = a_customer(delhi.pk, name="Other Co")
        stranger = Contact.objects.create(
            customer=other, territory_id=delhi.pk, first_name="Meena", is_primary=True
        )
        with pytest.raises(InvalidInputError):
            loose_quote(customer, contact_id=stranger.id)

        own = Contact.objects.create(
            customer=customer, territory_id=delhi.pk, first_name="Anil", is_primary=True
        )
        assert loose_quote(customer, contact_id=own.id).contact_id == own.id

    def test_an_empty_reference_is_none(self, delhi):  # noqa: F811
        quote = loose_quote(a_customer(delhi.pk), reference_no="   ")
        assert quote.reference_no is None

    def test_a_draft_is_edited_without_an_enquiry(self, delhi):  # noqa: F811
        customer = a_customer(delhi.pk, name="Sri Water")
        other = a_customer(delhi.pk, name="Blue Ltd")
        draft = loose_quote(customer, status="DRAFT")

        loose_quote(other, status="DRAFT", quote=draft, reference_no="PO-2")

        fresh(draft)
        assert draft.customer_id == other.id
        assert draft.to_company_name == "Blue Ltd"
        assert draft.reference_no == "PO-2"

    def test_a_quote_of_an_enquiry_is_never_reached_without_it(self, delhi):  # noqa: F811
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry, status="DRAFT")
        with pytest.raises(NotFoundError):
            loose_quote(enquiry.customer, status="DRAFT", quote=quote)

    def test_its_history_hangs_off_the_customer(self, delhi):  # noqa: F811
        customer = a_customer(delhi.pk)
        quote = loose_quote(customer)
        changes = SalesStatusChange.objects.filter(document_id=quote.id)
        assert changes.count() == 2  # created as a draft, then sent
        assert all(c.enquiry_id is None and c.customer_id == customer.id for c in changes)
        assert {c.territory_id for c in changes} == {customer.territory_id}


class TestQuotesOfAnEnquiry:
    def test_still_take_the_enquirys_customer_and_number(self, delhi):  # noqa: F811
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry, customer_id=uuid.uuid4(), reference_no="ignored")
        assert quote.customer_id == enquiry.customer_id
        assert quote.reference_no == enquiry.enquiry_no

    def test_follow_their_enquiry_to_another_customer(self, delhi):  # noqa: F811
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry, status="DRAFT")
        other = a_customer(delhi.pk, name="Moved Ltd")

        services.update_enquiry(enquiry_id=enquiry.id, actor_user_id=ACTOR, customer_id=other.id)

        fresh(quote)
        assert quote.customer_id == other.id


class TestMoves:
    def test_reject_reopen_revise_and_delete(self, delhi):  # noqa: F811
        customer = a_customer(delhi.pk)
        quote = loose_quote(customer)

        rejected = services.reject_quotation(
            enquiry_id=None, quote_id=quote.id, actor_user_id=ACTOR
        )
        assert rejected is None  # no enquiry to answer with
        fresh(quote)
        assert quote.status == QuotationStatus.REJECTED

        services.reopen_quotation(enquiry_id=None, quote_id=quote.id, actor_user_id=ACTOR)
        fresh(quote)
        assert quote.status == QuotationStatus.SENT

        revision = services.revise_quotation(
            enquiry_id=None, quote_id=quote.id, actor_user_id=ACTOR, reason="Lower price"
        )
        assert revision.enquiry_id is None
        assert revision.customer_id == customer.id
        assert revision.quote_no == f"{quote.quote_no}-R1"

        services.delete_quotation(enquiry_id=None, quote_id=revision.id, actor_user_id=ACTOR)
        fresh(quote)
        assert quote.status == QuotationStatus.SENT  # the earlier version is live again
        assert not Quotation.objects.filter(pk=revision.pk).exists()
        assert SalesStatusChange.objects.filter(
            document=SalesDocument.QUOTATION, document_id=revision.id, to_status="DELETED"
        ).exists()


class TestWhoSeesIt:
    def test_its_maker_and_nobody_outside_their_chart(self, delhi):  # noqa: F811
        maker, stranger = uuid.uuid4(), uuid.uuid4()
        quote = loose_quote(a_customer(delhi.pk), actor=maker)

        with people_scope(frozenset({maker})):
            assert list(selectors.list_quotes_without_enquiry()) == [quote]
        with people_scope(frozenset({stranger})):
            assert not selectors.list_quotes_without_enquiry().exists()
            assert selectors.get_quote_without_enquiry(quote_id=quote.id) is None

    def test_nobody_deciding_is_an_error_not_everything(self, delhi):  # noqa: F811
        loose_quote(a_customer(delhi.pk))
        token = visible_people.set(NOT_SET)
        try:
            with pytest.raises(PeopleScopeMissingError):
                list(selectors.list_quotes_without_enquiry())
        finally:
            visible_people.reset(token)


def their_customer(org, client, name=None) -> Customer:  # noqa: F811
    """A customer the person made, so the people test lets them pick it."""
    return Customer.all_territories.create(
        territory_id=org.dealer.pk,
        name=name or f"Customer {uuid.uuid4().hex[:8]}",
        created_by_user_id=client.user_id,
    )


class TestTheApi:
    QUOTES = ("dms.quotation.view", "dms.quotation.create")

    def _payload(self, org, customer, **extra):  # noqa: F811
        return {**quote_payload(org), "customer_id": str(customer.pk), **extra}

    def test_creates_lists_and_reads_one(self, org):  # noqa: F811
        client = person(org, *self.QUOTES)
        customer = their_customer(org, client, name="Sri Water")

        made = client.post(
            f"{base(org)}/quotations/",
            self._payload(org, customer, reference_no="PO-9"),
            format="json",
        )
        assert made.status_code == 201, made.data
        assert made.data["enquiry_id"] is None
        assert made.data["customer_name"] == "Sri Water"
        assert made.data["reference_no"] == "PO-9"

        listed = client.get(f"{base(org)}/quotations/")
        assert [q["id"] for q in listed.data] == [made.data["id"]]

    def test_needs_create(self, org):  # noqa: F811
        client = person(org, "dms.quotation.view")
        customer = their_customer(org, client)
        payload = self._payload(org, customer)
        response = client.post(f"{base(org)}/quotations/", payload, format="json")
        assert response.status_code == 403

    def test_somebody_elses_is_not_found(self, org):  # noqa: F811
        owner = person(org, *self.QUOTES, "dms.quotation.delete")
        other = person(org, *self.QUOTES, "dms.quotation.delete")
        customer = their_customer(org, owner)
        made = owner.post(f"{base(org)}/quotations/", self._payload(org, customer), format="json")
        assert made.status_code == 201, made.data

        assert other.get(f"{base(org)}/quotations/").data == []
        response = other.delete(f"{base(org)}/quotations/{made.data['id']}/")
        assert response.status_code == 404

    def test_converts_to_an_order_with_no_enquiry(self, org):  # noqa: F811
        client = person(
            org, *self.QUOTES, "dms.quotation.send", "dms.order.create", "dms.order.view"
        )
        customer = their_customer(org, client, name="Sri Water")
        made = client.post(
            f"{base(org)}/quotations/", self._payload(org, customer, status="SENT"), format="json"
        )
        assert made.status_code == 201, made.data

        response = client.post(f"{base(org)}/quotations/{made.data['id']}/convert/")
        assert response.status_code == 201, response.data
        assert response.data["enquiry_id"] is None
        assert response.data["enquiry_no"] is None
        assert str(response.data["customer_id"]) == str(customer.pk)
        assert response.data["customer_name"] == "Sri Water"

        # Its maker sees it; nobody outside their chart does.
        listed = client.get(f"{base(org)}/sales-orders/")
        assert [o["id"] for o in listed.data] == [response.data["id"]]
        other = person(org, "dms.order.view")
        assert other.get(f"{base(org)}/sales-orders/{response.data['id']}/").status_code == 404


class TestOrdersWithNoEnquiry:
    def _order(self, customer, quote_type=QuoteType.STANDARD, **extra):
        if quote_type == QuoteType.AMC:
            extra.setdefault("amc_type_id", an_amc_type(customer.territory_id).id)
        extra.setdefault("service_interval", "3 Months" if quote_type == QuoteType.AMC else "")
        quote = loose_quote(customer, type=quote_type, **extra)
        order = order_services.create_sales_order(
            enquiry_id=None, quote_id=quote.id, actor_user_id=ACTOR
        )
        return quote, order

    def test_is_for_the_quotes_customer_and_lives_where_they_live(self, delhi):  # noqa: F811
        customer = a_customer(delhi.pk, name="Sri Water")
        _, order = self._order(customer)

        assert order.enquiry_id is None
        assert order.customer_id == customer.id
        assert order.territory_id == customer.territory_id
        assert order.customer_name == "Sri Water"
        assert order.order_no == f"OC/DLM/{FY}/0001"

    def test_one_live_order_per_quote(self, delhi):  # noqa: F811
        quote, _ = self._order(a_customer(delhi.pk))
        with pytest.raises(ConflictError):
            order_services.create_sales_order(
                enquiry_id=None, quote_id=quote.id, actor_user_id=ACTOR
            )

    def test_a_standard_one_is_confirmed_with_no_site_and_voided(self, delhi):  # noqa: F811
        quote, order = self._order(a_customer(delhi.pk))

        order_services.confirm_sales_order(order_id=order.id, actor_user_id=ACTOR)
        fresh(quote, order)
        assert order.status == SalesOrderStatus.CONFIRMED
        assert order.site_id is None
        assert quote.status == QuotationStatus.CONFIRMED

        order_services.void_sales_order(
            order_id=order.id, actor_user_id=ACTOR, reason="Wrong price"
        )
        fresh(quote, order)
        assert order.status == SalesOrderStatus.VOID
        assert quote.status == QuotationStatus.SENT
        history = SalesStatusChange.objects.filter(document_id=order.id)
        assert {c.customer_id for c in history} == {order.customer_id}

    def test_an_amc_one_must_cover_one_of_the_customers_sites(self, delhi):  # noqa: F811
        customer = a_customer(delhi.pk)
        _, order = self._order(customer, quote_type=QuoteType.AMC)
        order_services.update_sales_order(
            order_id=order.id,
            actor_user_id=ACTOR,
            amc_start=datetime.date(2027, 1, 1),
            amc_end=datetime.date(2027, 12, 31),
        )
        with pytest.raises(InvalidInputError):
            order_services.confirm_sales_order(order_id=order.id, actor_user_id=ACTOR)

    def test_a_draft_is_deleted(self, delhi):  # noqa: F811
        quote, order = self._order(a_customer(delhi.pk))
        assert order_services.delete_sales_order(order_id=order.id, actor_user_id=ACTOR) is None
        assert not SalesOrder.objects.filter(pk=order.pk).exists()
        fresh(quote)
        assert quote.status == QuotationStatus.SENT


class TestItemsFitTheQuote:
    """R3 (the owner, 2026-12-18): a quote line takes only an item of the quote's territory."""

    def test_another_territorys_item_is_refused_even_for_the_owner(self, delhi):  # noqa: F811
        customer = a_customer(delhi.pk, name="Sri Water")
        theirs = ProductCatalog.all_territories.create(
            territory_id=uuid.uuid4(), name="Elsewhere kit", base_price=1
        )
        root = uuid.uuid4()
        with item_scope(ItemPlace(root, root, sees_everything=True)):
            with pytest.raises(ItemNotForThisTerritoryError):
                loose_quote(customer, items=[{**LINE, "product_id": theirs.id}])

    def test_its_own_territorys_item_is_taken(self, delhi):  # noqa: F811
        customer = a_customer(delhi.pk, name="Sri Water")
        ours = ProductCatalog.all_territories.create(
            territory_id=delhi.pk, name="Delhi kit", base_price=1
        )
        root = uuid.uuid4()
        with item_scope(ItemPlace(root, root, sees_everything=True)):
            quote = loose_quote(customer, items=[{**LINE, "product_id": ours.id}])
        assert quote.items.get().product_id == ours.id
