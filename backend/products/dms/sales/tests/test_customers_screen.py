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
from products.dms.sales.models import Quotation, QuoteType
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

    chart = Position.objects.of(org, AppCode.DMS)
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
            return services.create_sales_order(
                enquiry_id=enquiry_id, quote_id=quote.id, actor_user_id=actor_id
            )
    finally:
        current_tenant_db.reset(token)


def _as(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


# A customer is a COMPANY; its contacts are their own records (2026-11-30).
ACME = {"name": "Acme Foods", "email": "ravi@acme.example"}
RAVI = {"name": "Ravi", "phone": "9000000001", "email": "ravi@acme.example"}


def new_company(client, world, body=None, contacts=()):
    """A company, then each contact made on Sales -> Contacts and attached to it."""
    company = client.post(
        f"{world['base']}/customers/directory/", body or ACME, format="json"
    ).json()
    made = [
        client.post(
            f"{world['base']}/contacts/", {**contact, "company_id": company["id"]}, format="json"
        ).json()
        for contact in contacts
    ]
    return company, made

MILL_ROAD = {
    "street1": "12 Mill Road",
    "street2": "Peenya",
    "city": "Bengaluru",
    "state": "Karnataka",
    "zip_code": "560058",
    "country": "India",
}


class TestNewCustomer:
    def test_files_it_at_the_persons_dealership_with_no_enquiries_yet(self, world):
        resp = _as(world["rep_a"]).post(
            f"{world['base']}/customers/directory/", ACME, format="json"
        )

        assert resp.status_code == status.HTTP_201_CREATED, resp.content
        body = resp.json()
        assert body["name"] == "Acme Foods"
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

    def test_a_name_is_required(self, world):
        resp = _as(world["rep_a"]).post(
            f"{world['base']}/customers/directory/", {"name": "   "}, format="json"
        )

        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_needs_dms_customer_create(self, world):
        resp = _as(world["advisor_a"]).post(
            f"{world['base']}/customers/directory/", ACME, format="json"
        )

        assert resp.status_code == status.HTTP_403_FORBIDDEN


class TestCompaniesAndContacts:
    def test_a_company_is_name_email_and_two_addresses(self, world):
        resp = _as(world["rep_a"]).post(
            f"{world['base']}/customers/directory/",
            {**ACME, "billing_address": MILL_ROAD, "shipping_address": {"city": "Mysuru"}},
            format="json",
        )

        assert resp.status_code == status.HTTP_201_CREATED, resp.content
        body = resp.json()
        assert body["billing_address"] == MILL_ROAD
        assert body["shipping_address"]["city"] == "Mysuru"
        assert body["contacts"] == []

    def test_a_contact_is_made_on_its_own_and_attached_later(self, world):
        client = _as(world["rep_a"])
        alone = client.post(f"{world['base']}/contacts/", RAVI, format="json")
        assert alone.status_code == status.HTTP_201_CREATED, alone.content
        assert alone.json()["company"] is None

        company, _ = new_company(client, world)
        attached = client.patch(
            f"{world['base']}/contacts/{alone.json()['id']}/",
            {"company_id": company["id"]},
            format="json",
        )

        assert attached.json()["company"] == {"id": company["id"], "name": "Acme Foods"}
        listed = client.get(f"{world['base']}/customers/{company['id']}/").json()
        assert [c["name"] for c in listed["contacts"]] == ["Ravi"]

    def test_a_contact_needs_a_name(self, world):
        resp = _as(world["rep_a"]).post(
            f"{world['base']}/contacts/", {"name": "", "phone": "1"}, format="json"
        )

        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_contacts_need_their_own_permission(self, world):
        resp = _as(world["advisor_a"]).post(f"{world['base']}/contacts/", RAVI, format="json")

        assert resp.status_code == status.HTTP_403_FORBIDDEN

    def test_another_dealers_contact_is_not_found(self, world):
        mine = _as(world["rep_a"]).post(f"{world['base']}/contacts/", RAVI, format="json").json()

        resp = _as(world["rep_b"]).get(f"{world['base']}/contacts/{mine['id']}/")

        assert resp.status_code == status.HTTP_404_NOT_FOUND

    def test_an_enquiry_may_be_for_a_contact_alone(self, world):
        client = _as(world["rep_a"])
        ravi = client.post(f"{world['base']}/contacts/", RAVI, format="json").json()

        enquiry = client.post(
            f"{world['base']}/enquiries/", {"contact_id": ravi["id"]}, format="json"
        ).json()

        assert enquiry["customer_id"] is None
        assert enquiry["customer"] is None
        assert enquiry["customer_name"] == "Ravi"
        assert enquiry["contact"]["phone"] == "9000000001"

    def test_an_enquiry_needs_a_company_or_a_contact(self, world):
        resp = _as(world["rep_a"]).post(
            f"{world['base']}/enquiries/", {"remarks": "Someone rang"}, format="json"
        )

        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_a_contact_with_a_company_brings_the_company(self, world):
        client = _as(world["rep_a"])
        company, (ravi,) = new_company(client, world, contacts=[RAVI])

        enquiry = client.post(
            f"{world['base']}/enquiries/", {"contact_id": ravi["id"]}, format="json"
        ).json()

        assert enquiry["customer_id"] == company["id"]
        assert enquiry["contact_id"] == ravi["id"]

    def test_with_both_the_contact_must_be_attached_to_the_company(self, world):
        client = _as(world["rep_a"])
        _acme, (ravi,) = new_company(client, world, contacts=[RAVI])
        blue, _ = new_company(client, world, {"name": "Blue Hotels"})

        resp = client.post(
            f"{world['base']}/enquiries/",
            {"customer_id": blue["id"], "contact_id": ravi["id"]},
            format="json",
        )

        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_with_no_contact_named_an_enquiry_shows_the_companys_first(self, world):
        client = _as(world["rep_a"])
        company, _ = new_company(client, world, contacts=[RAVI, {"name": "Meena"}])

        enquiry = client.post(
            f"{world['base']}/enquiries/", {"customer_id": company["id"]}, format="json"
        ).json()

        assert enquiry["contact_id"] is None
        assert enquiry["contact"]["name"] == "Ravi"

    def test_a_contact_an_enquiry_is_for_alone_cannot_be_deleted(self, world):
        client = _as(world["rep_a"])
        ravi = client.post(f"{world['base']}/contacts/", RAVI, format="json").json()
        client.post(f"{world['base']}/enquiries/", {"contact_id": ravi["id"]}, format="json")

        resp = client.delete(f"{world['base']}/contacts/{ravi['id']}/")

        assert resp.status_code == status.HTTP_409_CONFLICT

    def test_moving_a_contact_away_from_its_enquirys_company_is_refused(self, world):
        client = _as(world["rep_a"])
        acme, (ravi,) = new_company(client, world, contacts=[RAVI])
        blue, _ = new_company(client, world, {"name": "Blue Hotels"})
        client.post(
            f"{world['base']}/enquiries/",
            {"customer_id": acme["id"], "contact_id": ravi["id"]},
            format="json",
        )

        resp = client.patch(
            f"{world['base']}/contacts/{ravi['id']}/", {"company_id": blue["id"]}, format="json"
        )

        assert resp.status_code == status.HTTP_409_CONFLICT

    def test_an_enquiry_needs_a_customer(self, world):
        resp = _as(world["rep_a"]).post(
            f"{world['base']}/enquiries/", {"remarks": "Someone rang"}, format="json"
        )

        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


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

        root = Territory.objects.root_for(world["org"], AppCode.DMS)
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
