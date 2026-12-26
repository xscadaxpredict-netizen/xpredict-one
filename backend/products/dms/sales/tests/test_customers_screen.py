"""
Sales -> Customers (the owner, 2026-11-26): the list, New Customer, Edit.

`customers/directory/` lists every customer the person may see, with how many
enquiries and orders point at each; POST adds one where the person files new
records. `customers/<id>/` reads and edits one. There is no delete yet.

The rules pinned here: the territory wall (another dealership's customer is a
404, never a 403), the permissions (`dms.customer.view` / `.create` /
`.update`), one customer per name per territory ignoring case (409), a name is
required, and editing a customer never rewrites an enquiry's snapshot.
"""

from __future__ import annotations

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS, add_dealer
from core.accounts.models import User
from core.billing.models import AppSubscription, SubscriptionStatus
from core.organizations.models import (
    Membership,
    MembershipStatus,
    Organization,
    OrganizationStatus,
)
from core.organizations.services import add_position, grant_app_access
from core.permissions.models import AppCode, Role
from products.dms.sales import services
from products.dms.sales.models import Quotation
from products.shared.models import QuoteType
from products.shared.services import sales_orders as order_services
from shared.base_models import people_scope, territory_scope

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


def _org() -> Organization:
    org = Organization.objects.create(
        name="Customers Org",
        slug="customers-org",
        db_name=TEST_TENANT_ALIAS,
        db_host="127.0.0.1",
        db_port=3306,
        status=OrganizationStatus.ACTIVE,
    )
    AppSubscription.objects.create(
        organization=org, app_id=AppCode.DMS, status=SubscriptionStatus.ACTIVE
    )
    return org


def _chart(org):
    """
    Sales Manager, with Sales Executive under it (C72 piece 4): a customer is
    its creator's, seen by them and those above them on the chart.
    """
    manager = add_position(organization=org, name="Sales Manager")
    executive = add_position(organization=org, name="Sales Executive", reports_to_id=manager.pk)
    return {"manager": manager, "executive": executive}


def _person(org, territory, email, role_code, position=None):
    user = User.objects.create_user(email=email, password="password123")
    membership = Membership.objects.create(
        user=user, organization=org, status=MembershipStatus.ACTIVE
    )
    grant_app_access(
        membership=membership,
        app=AppCode.DMS,
        role=Role.objects.get(app_id=AppCode.DMS, code=role_code),
        territories=[territory],
        position=position or _chart_of(org)["executive"],
    )
    return user


def _chart_of(org):
    from core.organizations.models import Position

    chart = Position.objects.of(org)
    return {
        "manager": chart.get(name="Sales Manager"),
        "executive": chart.get(name="Sales Executive"),
    }


@pytest.fixture
def world():
    org = _org()
    dealer_a = add_dealer(organization=org, name="Dealer A")
    dealer_b = add_dealer(organization=org, name="Dealer B")
    chart = _chart(org)
    return {
        "org": org,
        "a": dealer_a,
        "rep_a": _person(org, dealer_a, "rep.a@example.com", "dms.sales_representative"),
        "rep_b": _person(org, dealer_b, "rep.b@example.com", "dms.sales_representative"),
        # Above the reps on the chart, so the reps' customers are theirs to see.
        "advisor_a": _person(
            org, dealer_a, "advisor.a@example.com", "dms.service_advisor", chart["manager"]
        ),
        "tech_a": _person(org, dealer_a, "tech.a@example.com", "dms.technician"),
        "base": f"/api/v1/orgs/{org.slug}/dms/sales",
    }


def _draft_order(enquiry_id, actor_id):
    """A sent quote on the enquiry, converted: a DRAFT sales order."""
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        with territory_scope(None), people_scope(None):
            services.save_quotation(
                enquiry_id=enquiry_id,
                actor_user_id=actor_id,
                existing_quote_id=None,
                quote_data={
                    "type": QuoteType.STANDARD,
                    "title": "Plant",
                    "status": "SENT",
                    "terms": "",
                    "from_details": {},
                    "to_details": {},
                    "items": [
                        {
                            "description": "Plant",
                            "base_price": 1000,
                            "margin": 0,
                            "gst_rate": 18,
                            "quantity": 1,
                        }
                    ],
                    "selected_bank_id": None,
                    "amc_type": "",
                    "service_interval": "",
                },
            )
            quote = Quotation.objects.get(enquiry_id=enquiry_id)
            return order_services.create_sales_order(
                enquiry_id=enquiry_id, quote_id=quote.id, actor_user_id=actor_id
            )
    finally:
        current_tenant_db.reset(token)


def _as(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


# A CUSTOMER, ZOHO INVENTORY'S KIND (2026-12-01): one record, its contact persons inside.
ACME = {"name": "Acme Foods", "email": "ravi@acme.example"}
RAVI = {"first_name": "Ravi", "mobile": "9000000001", "email": "ravi@acme.example"}
MEENA = {"salutation": "Ms.", "first_name": "Meena", "last_name": "Rao", "work_phone": "080123"}


def new_customer(client, world, body=None, people=()):
    """A customer with its contact persons, made on Sales -> Customers."""
    resp = client.post(
        f"{world['base']}/customers/directory/",
        {**(body or ACME), "contact_persons": list(people)},
        format="json",
    )
    assert resp.status_code == status.HTTP_201_CREATED, resp.content
    customer = resp.json()
    return customer, customer["contacts"]


MILL_ROAD = {
    "attention": "Stores",
    "street1": "12 Mill Road",
    "street2": "Peenya",
    "city": "Bengaluru",
    "state": "Karnataka",
    "zip_code": "560058",
    "country": "India",
    "phone": "080999",
}

# A real-shaped GSTIN (its check character is right) and its PAN.
GSTIN = "29AABCU9603R1ZJ"


class TestNewCustomer:
    def test_files_it_at_the_persons_dealership_with_no_enquiries_yet(self, world):
        resp = _as(world["rep_a"]).post(
            f"{world['base']}/customers/directory/", ACME, format="json"
        )

        assert resp.status_code == status.HTTP_201_CREATED, resp.content
        body = resp.json()
        assert body["name"] == "Acme Foods"
        assert body["customer_type"] == "BUSINESS"
        assert body["email"] == "ravi@acme.example"
        assert body["enquiry_count"] == 0
        assert body["order_count"] == 0

        # The enquiry form's picker (filed at the same dealership) finds it too.
        picked = _as(world["rep_a"]).get(f"{world['base']}/customers/")
        assert [c["name"] for c in picked.json()] == ["Acme Foods"]

    def test_the_same_name_again_in_any_case_is_refused(self, world):
        client = _as(world["rep_a"])
        client.post(f"{world['base']}/customers/directory/", ACME, format="json")

        again = client.post(
            f"{world['base']}/customers/directory/", {"name": "  ACME foods "}, format="json"
        )

        assert again.status_code == status.HTTP_409_CONFLICT
        assert again.json()["code"] == "customer_name_taken"

    def test_another_dealership_may_have_a_customer_of_the_same_name(self, world):
        _as(world["rep_a"]).post(f"{world['base']}/customers/directory/", ACME, format="json")

        other = _as(world["rep_b"]).post(
            f"{world['base']}/customers/directory/", {"name": "Acme Foods"}, format="json"
        )

        assert other.status_code == status.HTTP_201_CREATED, other.content

    def test_a_display_name_is_required(self, world):
        resp = _as(world["rep_a"]).post(
            f"{world['base']}/customers/directory/", {"name": "   "}, format="json"
        )

        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_needs_dms_customer_create(self, world):
        resp = _as(world["advisor_a"]).post(
            f"{world['base']}/customers/directory/", ACME, format="json"
        )

        assert resp.status_code == status.HTTP_403_FORBIDDEN


class TestTheCustomerRecord:
    def test_holds_zohos_fields_and_two_address_blocks(self, world):
        resp = _as(world["rep_a"]).post(
            f"{world['base']}/customers/directory/",
            {
                **ACME,
                "customer_type": "BUSINESS",
                "company_name": "Acme Foods Pvt Ltd",
                "work_phone": "080111",
                "mobile": "9000000002",
                "gst_treatment": "REGISTERED_REGULAR",
                "gstin": GSTIN.lower(),
                "place_of_supply": "Karnataka",
                "pan": "aabcu9603r",
                "payment_terms": "NET_30",
                "website": "acme.example",
                "billing_address": MILL_ROAD,
                "shipping_address": {"city": "Mysuru"},
            },
            format="json",
        )

        assert resp.status_code == status.HTTP_201_CREATED, resp.content
        body = resp.json()
        assert body["company_name"] == "Acme Foods Pvt Ltd"
        assert (body["gstin"], body["pan"]) == (GSTIN, "AABCU9603R")
        assert (body["gst_treatment"], body["payment_terms"]) == ("REGISTERED_REGULAR", "NET_30")
        assert body["billing_address"] == MILL_ROAD
        assert body["shipping_address"]["city"] == "Mysuru"
        assert body["contacts"] == []

    def test_an_individual_is_a_customer_too(self, world):
        customer, people = new_customer(
            _as(world["rep_a"]),
            world,
            {"name": "Walk-in Ravi", "customer_type": "INDIVIDUAL"},
            people=[RAVI],
        )
        assert customer["customer_type"] == "INDIVIDUAL"
        assert [p["name"] for p in people] == ["Ravi"]

    def test_a_registered_customer_needs_its_gstin(self, world):
        resp = _as(world["rep_a"]).post(
            f"{world['base']}/customers/directory/",
            {**ACME, "gst_treatment": "REGISTERED_REGULAR"},
            format="json",
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_a_malformed_gstin_or_pan_is_refused(self, world):
        client = _as(world["rep_a"])
        bad_gstin = client.post(
            f"{world['base']}/customers/directory/",
            {**ACME, "gst_treatment": "REGISTERED_REGULAR", "gstin": "29AABCU9603R1ZA"},
            format="json",
        )
        bad_pan = client.post(
            f"{world['base']}/customers/directory/", {**ACME, "pan": "12345"}, format="json"
        )
        assert bad_gstin.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert bad_pan.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_an_unknown_choice_is_refused(self, world):
        resp = _as(world["rep_a"]).post(
            f"{world['base']}/customers/directory/",
            {**ACME, "payment_terms": "NET_7"},
            format="json",
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


class TestContactPersons:
    def test_live_inside_the_customer_and_the_first_is_the_primary(self, world):
        _customer, people = new_customer(_as(world["rep_a"]), world, people=[RAVI, MEENA])

        assert [(p["name"], p["is_primary"]) for p in people] == [
            ("Ravi", True),
            ("Ms. Meena Rao", False),
        ]
        assert people[0]["phone"] == "9000000001"
        assert people[1]["phone"] == "080123"

    def test_another_may_be_marked_primary(self, world):
        _customer, people = new_customer(
            _as(world["rep_a"]), world, people=[RAVI, {**MEENA, "is_primary": True}]
        )
        assert [p["name"] for p in people if p["is_primary"]] == ["Ms. Meena Rao"]
        # The primary is listed first.
        assert people[0]["name"] == "Ms. Meena Rao"

    def test_the_list_sent_is_the_whole_list(self, world):
        client = _as(world["rep_a"])
        customer, (_ravi, meena) = new_customer(client, world, people=[RAVI, MEENA])

        resp = client.patch(
            f"{world['base']}/customers/{customer['id']}/",
            {"contact_persons": [{"id": meena["id"], "first_name": "Meena", "last_name": "R"}]},
            format="json",
        )

        assert resp.status_code == status.HTTP_200_OK, resp.content
        assert [(p["id"], p["name"], p["is_primary"]) for p in resp.json()["contacts"]] == [
            (meena["id"], "Ms. Meena R", True)
        ]

    def test_leaving_the_list_out_keeps_the_people(self, world):
        client = _as(world["rep_a"])
        customer, _people = new_customer(client, world, people=[RAVI])

        resp = client.patch(
            f"{world['base']}/customers/{customer['id']}/", {"website": "acme.in"}, format="json"
        )

        assert [p["name"] for p in resp.json()["contacts"]] == ["Ravi"]

    def test_every_person_needs_a_first_name(self, world):
        resp = _as(world["rep_a"]).post(
            f"{world['base']}/customers/directory/",
            {**ACME, "contact_persons": [{"first_name": "  ", "mobile": "1"}]},
            format="json",
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_another_customers_person_cannot_be_edited_through_this_one(self, world):
        client = _as(world["rep_a"])
        _acme, (ravi,) = new_customer(client, world, people=[RAVI])
        blue, _ = new_customer(client, world, {"name": "Blue Hotels"})

        resp = client.patch(
            f"{world['base']}/customers/{blue['id']}/",
            {"contact_persons": [{"id": ravi["id"], "first_name": "Ravi"}]},
            format="json",
        )
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    def test_the_picker_offers_people_with_their_customer(self, world):
        client = _as(world["rep_a"])
        customer, (ravi,) = new_customer(client, world, people=[RAVI])

        rows = client.get(f"{world['base']}/contacts/picker/").json()

        assert rows == [
            {
                "id": ravi["id"],
                "name": "Ravi",
                "email": "ravi@acme.example",
                "phone": "9000000001",
                "customer": {"id": customer["id"], "name": "Acme Foods"},
            }
        ]
        assert _as(world["rep_b"]).get(f"{world['base']}/contacts/picker/").json() == []

    def test_there_is_no_contacts_page_any_more(self, world):
        resp = _as(world["rep_a"]).get(f"{world['base']}/contacts/")
        assert resp.status_code == status.HTTP_404_NOT_FOUND


class TestTheEnquirysCustomer:
    def test_an_enquiry_needs_a_customer(self, world):
        resp = _as(world["rep_a"]).post(
            f"{world['base']}/enquiries/", {"remarks": "Someone rang"}, format="json"
        )

        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_a_contact_person_picked_alone_brings_the_customer(self, world):
        client = _as(world["rep_a"])
        customer, (ravi,) = new_customer(client, world, people=[RAVI])

        enquiry = client.post(
            f"{world['base']}/enquiries/", {"contact_id": ravi["id"]}, format="json"
        ).json()

        assert enquiry["customer_id"] == customer["id"]
        assert enquiry["contact_id"] == ravi["id"]

    def test_the_contact_must_be_one_of_the_customers_people(self, world):
        client = _as(world["rep_a"])
        _acme, (ravi,) = new_customer(client, world, people=[RAVI])
        blue, _ = new_customer(client, world, {"name": "Blue Hotels"})

        resp = client.post(
            f"{world['base']}/enquiries/",
            {"customer_id": blue["id"], "contact_id": ravi["id"]},
            format="json",
        )

        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_with_no_contact_named_an_enquiry_shows_the_primary(self, world):
        client = _as(world["rep_a"])
        customer, _ = new_customer(client, world, people=[RAVI, {**MEENA, "is_primary": True}])

        enquiry = client.post(
            f"{world['base']}/enquiries/", {"customer_id": customer["id"]}, format="json"
        ).json()

        assert enquiry["contact_id"] is None
        assert enquiry["contact"]["name"] == "Ms. Meena Rao"

    def test_removing_the_person_an_enquiry_named_falls_back_to_the_primary(self, world):
        client = _as(world["rep_a"])
        customer, (ravi, meena) = new_customer(client, world, people=[RAVI, MEENA])
        enquiry = client.post(
            f"{world['base']}/enquiries/",
            {"customer_id": customer["id"], "contact_id": meena["id"]},
            format="json",
        ).json()

        client.patch(
            f"{world['base']}/customers/{customer['id']}/",
            {"contact_persons": [{"id": ravi["id"], "first_name": "Ravi"}]},
            format="json",
        )

        after = client.get(f"{world['base']}/enquiries/{enquiry['id']}/").json()
        assert after["contact_id"] is None
        assert after["contact"]["name"] == "Ravi"


class TestTheList:
    def test_counts_the_enquiries_that_point_at_a_customer(self, world):
        client = _as(world["rep_a"])
        customer = client.post(
            f"{world['base']}/customers/directory/", ACME, format="json"
        ).json()
        client.post(
            f"{world['base']}/enquiries/",
            {"customer_name": "Acme Foods", "customer_id": customer["id"], "phone": "9000000001"},
            format="json",
        )

        listed = client.get(f"{world['base']}/customers/directory/").json()

        assert [(c["name"], c["enquiry_count"], c["order_count"]) for c in listed] == [
            ("Acme Foods", 1, 0)
        ]

    def test_says_where_each_company_is_filed(self, world):
        # Two companies may share a name in two territories (2026-11-30): the
        # list tells them apart by the territory's name.
        _as(world["rep_a"]).post(f"{world['base']}/customers/directory/", ACME, format="json")
        _as(world["rep_b"]).post(f"{world['base']}/customers/directory/", ACME, format="json")

        mine = _as(world["rep_a"]).get(f"{world['base']}/customers/directory/").json()

        assert [(c["name"], c["territory_name"]) for c in mine] == [("Acme Foods", "Dealer A")]

    def test_counts_every_sales_order_a_draft_too(self, world):
        # The panel's Sales Orders tab lists drafts and voided orders, so the
        # count is of every order, not only confirmed ones (2026-11-30).
        client = _as(world["rep_a"])
        customer = client.post(f"{world['base']}/customers/directory/", ACME, format="json").json()
        enquiry = client.post(
            f"{world['base']}/enquiries/", {"customer_id": customer["id"]}, format="json"
        ).json()
        _draft_order(enquiry["id"], world["rep_a"].id)

        listed = client.get(f"{world['base']}/customers/directory/").json()

        assert [(c["enquiry_count"], c["order_count"]) for c in listed] == [(1, 1)]

    def test_a_viewer_sees_the_list(self, world):
        _as(world["rep_a"]).post(f"{world['base']}/customers/directory/", ACME, format="json")

        listed = _as(world["advisor_a"]).get(f"{world['base']}/customers/directory/")

        assert listed.status_code == status.HTTP_200_OK
        assert [c["name"] for c in listed.json()] == ["Acme Foods"]

    def test_needs_dms_customer_view(self, world):
        resp = _as(world["tech_a"]).get(f"{world['base']}/customers/directory/")

        assert resp.status_code == status.HTTP_403_FORBIDDEN


class TestTheTerritoryWall:
    def test_another_dealerships_customer_does_not_exist_for_you(self, world):
        customer = _as(world["rep_a"]).post(
            f"{world['base']}/customers/directory/", ACME, format="json"
        ).json()
        rep_b = _as(world["rep_b"])

        assert rep_b.get(f"{world['base']}/customers/directory/").json() == []
        # 404, not 403: a record you may not see looks like one that never existed.
        assert rep_b.get(f"{world['base']}/customers/{customer['id']}/").status_code == 404
        edit = rep_b.patch(
            f"{world['base']}/customers/{customer['id']}/", {"name": "Stolen"}, format="json"
        )
        assert edit.status_code == status.HTTP_404_NOT_FOUND


class TestEditCustomer:
    def _customer_with_enquiry(self, world):
        client = _as(world["rep_a"])
        customer = client.post(
            f"{world['base']}/customers/directory/", ACME, format="json"
        ).json()
        enquiry = client.post(
            f"{world['base']}/enquiries/",
            {"customer_name": "Acme Foods", "customer_id": customer["id"], "phone": "9000000001"},
            format="json",
        ).json()
        return client, customer, enquiry

    def test_changes_the_customer_and_the_enquiry_reads_the_new_contact(self, world):
        client, customer, enquiry = self._customer_with_enquiry(world)

        resp = client.patch(
            f"{world['base']}/customers/{customer['id']}/",
            {"name": "Acme Foods Pvt Ltd", "billing_address": {"city": "Hubli"}},
            format="json",
        )

        assert resp.status_code == status.HTTP_200_OK, resp.content
        assert resp.json()["name"] == "Acme Foods Pvt Ltd"
        assert resp.json()["billing_address"]["city"] == "Hubli"
        assert resp.json()["email"] == "ravi@acme.example"  # untouched fields stay
        assert resp.json()["enquiry_count"] == 1
        # The enquiry reads its customer (2026-11-27): the new name and address
        # show there (it keeps no copy, `0022`).
        after = client.get(f"{world['base']}/enquiries/{enquiry['id']}/").json()
        assert after["customer_name"] == "Acme Foods Pvt Ltd"
        assert after["customer"]["billing_address"]["city"] == "Hubli"

    def test_renaming_onto_another_customers_name_is_refused(self, world):
        client = _as(world["rep_a"])
        client.post(f"{world['base']}/customers/directory/", ACME, format="json")
        other = client.post(
            f"{world['base']}/customers/directory/", {"name": "Blue Hotels"}, format="json"
        ).json()

        resp = client.patch(
            f"{world['base']}/customers/{other['id']}/", {"name": "acme foods"}, format="json"
        )

        assert resp.status_code == status.HTTP_409_CONFLICT
        assert resp.json()["code"] == "customer_name_taken"

    def test_keeping_its_own_name_is_not_a_clash(self, world):
        client = _as(world["rep_a"])
        customer = client.post(
            f"{world['base']}/customers/directory/", ACME, format="json"
        ).json()

        resp = client.patch(
            f"{world['base']}/customers/{customer['id']}/",
            {"name": "ACME FOODS", "phone": "9000000002"},
            format="json",
        )

        assert resp.status_code == status.HTTP_200_OK, resp.content
        assert resp.json()["name"] == "ACME FOODS"

    def test_needs_dms_customer_update(self, world):
        customer = _as(world["rep_a"]).post(
            f"{world['base']}/customers/directory/", ACME, format="json"
        ).json()

        resp = _as(world["advisor_a"]).patch(
            f"{world['base']}/customers/{customer['id']}/", {"phone": "9000000002"}, format="json"
        )

        assert resp.status_code == status.HTTP_403_FORBIDDEN


class TestTheEnquiryPicker:
    """
    The enquiry form's picker follows the territory wall like Sales -> Customers
    (the owner, 2026-11-27): your territory and everything below it. It used to
    offer only the one territory the enquiry would be filed in.
    """

    def _manager_at_the_top(self, world):
        from core.organizations.models import Territory

        root = Territory.objects.root_for(world["org"])
        return _person(
            world["org"],
            root,
            "manager.top@example.com",
            "dms.manager",
            _chart_of(world["org"])["manager"],
        )

    def _two_dealers_customers(self, world):
        a = _as(world["rep_a"]).post(f"{world['base']}/customers/directory/", ACME, format="json")
        b = _as(world["rep_b"]).post(
            f"{world['base']}/customers/directory/", {"name": "Blue Hotels"}, format="json"
        )
        return a.json(), b.json()

    def test_somebody_at_the_top_is_offered_every_dealerships_customers(self, world):
        self._two_dealers_customers(world)
        top = _as(self._manager_at_the_top(world))

        picked = top.get(f"{world['base']}/customers/").json()

        assert sorted(c["name"] for c in picked) == ["Acme Foods", "Blue Hotels"]

    def test_and_may_raise_an_enquiry_for_one_of_them(self, world):
        acme, _ = self._two_dealers_customers(world)
        top = _as(self._manager_at_the_top(world))

        resp = top.post(
            f"{world['base']}/enquiries/",
            {"customer_name": "Acme Foods", "customer_id": acme["id"]},
            format="json",
        )

        assert resp.status_code == status.HTTP_201_CREATED, resp.content
        assert resp.json()["customer_id"] == acme["id"]
        # No contact attached to it: none to show.
        assert resp.json()["contact"] is None

    def test_a_dealership_is_offered_only_its_own(self, world):
        self._two_dealers_customers(world)

        picked = _as(world["rep_b"]).get(f"{world['base']}/customers/").json()

        assert [c["name"] for c in picked] == ["Blue Hotels"]

    def test_another_dealerships_customer_cannot_be_used(self, world):
        acme, _ = self._two_dealers_customers(world)

        resp = _as(world["rep_b"]).post(
            f"{world['base']}/enquiries/",
            {"customer_name": "Acme Foods", "customer_id": acme["id"]},
            format="json",
        )

        # 404, as for any record outside your territory.
        assert resp.status_code == status.HTTP_404_NOT_FOUND
