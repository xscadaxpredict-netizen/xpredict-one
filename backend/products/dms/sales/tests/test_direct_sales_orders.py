"""
A DIRECT SALES ORDER (the owner, 2026-12-02).

- Made on Sales Orders with no quote and no enquiry, for a customer the person
  picks (maybe one of their contact persons), with a reference typed freely.
- What the form leaves empty comes from the customer; it lives -- and is
  numbered -- where the customer lives.
- Confirmed and voided on its own: no quote or enquiry moves with it.
- An enquiry and a quote are tied to an order only by converting the quote,
  one live order per enquiry (unchanged).
- Seen by its maker and the people above them; anybody else gets 404.
"""

from __future__ import annotations

import uuid

import pytest

from conftest import TEST_TENANT_ALIAS, a_customer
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
    tenant_db,  # noqa: F401 -- a fixture
)
from products.shared.models import Contact, Customer, QuoteType, SalesOrderStatus, SalesStatusChange
from products.shared.services import sales_orders as order_services
from shared.exceptions import ConflictError, InvalidInputError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


def direct(customer, **extra):
    extra.setdefault("items", [dict(LINE)])
    return order_services.create_direct_sales_order(
        customer_id=customer.id, actor_user_id=ACTOR, **extra
    )


class TestCreating:
    def test_has_no_quote_or_enquiry_and_takes_the_customers_details(self, delhi):  # noqa: F811
        customer = a_customer(delhi.pk, name="Sri Water")
        Customer.all_territories.filter(pk=customer.pk).update(
            gstin="29AABCU9603R1ZJ", billing_street1="Peenya", payment_terms="NET_30"
        )
        Contact.objects.create(
            customer=customer, territory_id=delhi.pk, first_name="Anil", is_primary=True
        )

        order = direct(customer, reference_no="PO-77")

        fresh(order)
        assert order.enquiry_id is None and order.quotation_id is None
        assert order.customer_id == customer.id
        assert order.territory_id == customer.territory_id
        assert order.order_no == f"OC/DLM/{FY}/0001"
        assert order.status == SalesOrderStatus.DRAFT
        assert order.reference_no == "PO-77"
        assert order.customer_name == "Sri Water"
        assert order.contact_person == "Anil"
        assert order.gst == "29AABCU9603R1ZJ"
        assert "Peenya" in order.billing_address
        assert order.payment_terms == "NET_30"
        assert order.items.count() == 1

    def test_what_the_form_says_wins_over_the_customer(self, delhi):  # noqa: F811
        order = direct(a_customer(delhi.pk, name="Sri Water"), customer_name="Sri Water Pvt Ltd")
        assert order.customer_name == "Sri Water Pvt Ltd"

    def test_needs_lines_and_a_known_type(self, delhi):  # noqa: F811
        customer = a_customer(delhi.pk)
        with pytest.raises(InvalidInputError):
            direct(customer, items=[])
        with pytest.raises(InvalidInputError):
            direct(customer, order_type="SPARES")

    def test_a_standard_one_has_no_amc_period(self, delhi):  # noqa: F811
        import datetime

        order = direct(a_customer(delhi.pk), amc_start=datetime.date(2027, 1, 1))
        assert order.amc_start is None

    def test_its_history_hangs_off_the_customer(self, delhi):  # noqa: F811
        customer = a_customer(delhi.pk)
        order = direct(customer)
        change = SalesStatusChange.objects.get(document_id=order.id)
        assert change.enquiry_id is None
        assert change.customer_id == customer.id


class TestItsLife:
    def test_confirmed_with_no_site_then_voided(self, delhi):  # noqa: F811
        order = direct(a_customer(delhi.pk))

        order_services.confirm_sales_order(order_id=order.id, actor_user_id=ACTOR)
        fresh(order)
        assert order.status == SalesOrderStatus.CONFIRMED
        assert order.site_id is None

        order_services.void_sales_order(
            order_id=order.id, actor_user_id=ACTOR, reason="Wrong customer"
        )
        fresh(order)
        assert order.status == SalesOrderStatus.VOID

    def test_a_draft_is_edited_with_its_reference_and_deleted(self, delhi):  # noqa: F811
        order = direct(a_customer(delhi.pk))
        order_services.update_sales_order(
            order_id=order.id, actor_user_id=ACTOR, reference_no="PO-2"
        )
        fresh(order)
        assert order.reference_no == "PO-2"

        order_services.delete_sales_order(order_id=order.id, actor_user_id=ACTOR)
        assert not type(order).objects.filter(pk=order.pk).exists()

    def test_an_amc_one_must_cover_one_of_the_customers_sites(self, delhi):  # noqa: F811
        import datetime

        order = direct(
            a_customer(delhi.pk),
            order_type=QuoteType.AMC,
            amc_type_id=an_amc_type(delhi.pk).id,
            service_interval="3 Months",
            amc_start=datetime.date(2027, 1, 1),
            amc_end=datetime.date(2027, 12, 31),
        )
        with pytest.raises(InvalidInputError):
            order_services.confirm_sales_order(order_id=order.id, actor_user_id=ACTOR)


class TestConvertingStaysOnePerEnquiry:
    def test_an_order_from_a_quote_carries_its_enquiry_and_quote(self, delhi):  # noqa: F811
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry)
        order = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )
        assert order.enquiry_id == enquiry.id
        assert order.quotation_id == quote.id
        assert order.reference_no == ""

        another = save_quote(enquiry)
        with pytest.raises(ConflictError):
            order_services.create_sales_order(
                enquiry_id=enquiry.id, quote_id=another.id, actor_user_id=ACTOR
            )

    def test_an_order_from_a_quote_ignores_a_typed_reference(self, delhi):  # noqa: F811
        enquiry = new_enquiry(delhi)
        quote = save_quote(enquiry)
        order = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )
        order_services.update_sales_order(order_id=order.id, actor_user_id=ACTOR, reference_no="X")
        fresh(order)
        assert order.reference_no == ""


def their_customer(org, client) -> Customer:  # noqa: F811
    return Customer.all_territories.create(
        territory_id=org.dealer.pk,
        name=f"Customer {uuid.uuid4().hex[:8]}",
        created_by_user_id=client.user_id,
    )


class TestTheApi:
    def payload(self, customer, **extra):
        return {
            "customer_id": str(customer.pk),
            "reference_no": "PO-9",
            "items": [{**LINE, "base_price": "100.00", "margin": "0", "gst_rate": "18"}],
            **extra,
        }

    def test_creates_and_lists_it(self, org):  # noqa: F811
        client = person(org, "dms.order.view", "dms.order.create")
        customer = their_customer(org, client)

        made = client.post(f"{base(org)}/sales-orders/", self.payload(customer), format="json")

        assert made.status_code == 201, made.data
        assert made.data["enquiry_id"] is None
        assert made.data["quotation_id"] is None
        assert made.data["quote_no"] is None
        assert made.data["reference_no"] == "PO-9"
        assert made.data["from_details"]["company_name"] == "Delhi Motors"
        listed = client.get(f"{base(org)}/sales-orders/")
        assert [o["id"] for o in listed.data] == [made.data["id"]]

    def test_needs_order_create(self, org):  # noqa: F811
        client = person(org, "dms.order.view")
        customer = their_customer(org, client)
        response = client.post(f"{base(org)}/sales-orders/", self.payload(customer), format="json")
        assert response.status_code == 403

    def test_somebody_elses_is_not_found(self, org):  # noqa: F811
        maker = person(org, "dms.order.view", "dms.order.create")
        other = person(org, "dms.order.view")
        made = maker.post(
            f"{base(org)}/sales-orders/", self.payload(their_customer(org, maker)), format="json"
        )
        assert made.status_code == 201, made.data

        assert other.get(f"{base(org)}/sales-orders/").data == []
        assert other.get(f"{base(org)}/sales-orders/{made.data['id']}/").status_code == 404


class TestFromAndTo:
    """The order keeps a quote's From / To (2026-12-02)."""

    def test_a_direct_order_is_from_its_territory_to_its_customer(self, delhi):  # noqa: F811
        customer = a_customer(delhi.pk)
        Customer.all_territories.filter(pk=customer.pk).update(
            pan="AABCU9603R", place_of_supply="Karnataka"
        )
        order = direct(customer)
        assert order.from_company_name == "Delhi Motors"
        assert order.pan == "AABCU9603R"
        assert order.place_of_supply == "Karnataka"

    def test_an_order_from_a_quote_copies_its_from_and_to(self, delhi):  # noqa: F811
        enquiry = new_enquiry(delhi)
        quote = save_quote(
            enquiry,
            from_details={"company_name": "Xpredict Automation", "gst": "29AAAAA0000A1Z5"},
            to_details={"pan": "ABCDE1234F", "state": "Kerala"},
        )
        order = order_services.create_sales_order(
            enquiry_id=enquiry.id, quote_id=quote.id, actor_user_id=ACTOR
        )
        assert order.from_company_name == "Xpredict Automation"
        assert order.from_gst == "29AAAAA0000A1Z5"
        assert order.pan == "ABCDE1234F"
        assert order.place_of_supply == "Kerala"

    def test_a_draft_edits_them(self, delhi):  # noqa: F811
        order = direct(a_customer(delhi.pk))
        order_services.update_sales_order(
            order_id=order.id, actor_user_id=ACTOR, from_phone="080-1234", place_of_supply="Goa"
        )
        fresh(order)
        assert order.from_phone == "080-1234"
        assert order.place_of_supply == "Goa"


class TestNoDraftStep:
    """The owner, 2026-12-15: an order is confirmed as it is made; Edit until invoiced."""

    def test_confirmed_at_once(self, delhi):  # noqa: F811
        order = direct(a_customer(delhi.pk, name="Direct Buyer"), confirm=True)
        assert order.status == SalesOrderStatus.CONFIRMED

    def test_an_amc_still_waits_for_its_confirm(self, delhi):  # noqa: F811
        customer = a_customer(delhi.pk, name="AMC Buyer")
        order = direct(
            customer, order_type=QuoteType.AMC, confirm=True, amc_type_id=an_amc_type(delhi.pk).id
        )
        assert order.status == SalesOrderStatus.DRAFT

    def test_without_confirm_it_is_a_draft(self, delhi):  # noqa: F811
        order = direct(a_customer(delhi.pk, name="Rep's Buyer"))
        assert order.status == SalesOrderStatus.DRAFT

