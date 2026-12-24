"""
Services -> Assets, step 2 (the owner, 2026-12-01): the endpoints and their
permissions.

`sms/assets/` lists and adds, `assets/<id>/` reads, edits and
deletes, `assets/choices/<item|customer|contact>/` feeds the form's pickers.
`sms.asset.view/create/update/delete` are held by NO built-in role -- the owner
alone at first -- so these tests give them through an organisation's own role.

Pinned: each method's permission (403), the territory wall and the people test
(another dealership's or a colleague's asset is 404, never 403), the services'
refusals reaching the client as 422 / 409, and the pickers offering only what
an asset may be.
"""

from __future__ import annotations

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS, add_dealer, also_give, subscribe
from core.accounts.models import User
from core.billing.models import AppSubscription, SubscriptionStatus
from core.organizations.models import (
    Membership,
    MembershipStatus,
    Organization,
    OrganizationStatus,
)
from core.organizations.services import add_position, grant_app_access
from core.permissions.models import AppCode, Permission, Role, RoleLevel, RolePermission
from products.dms.sales.models import Contact, Customer, ItemType, ProductCatalog
from shared.base_models import people_scope, territory_scope

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

ASSET_PERMISSIONS = ["sms.asset.view", "sms.asset.create", "sms.asset.update", "sms.asset.delete"]


def _org() -> Organization:
    org = Organization.objects.create(
        name="Assets Org",
        slug="assets-org",
        db_name=TEST_TENANT_ALIAS,
        db_host="127.0.0.1",
        db_port=3306,
        status=OrganizationStatus.ACTIVE,
    )
    AppSubscription.objects.create(
        organization=org, app_id=AppCode.DMS, status=SubscriptionStatus.ACTIVE
    )
    subscribe(org, "sms")
    return org


def _role(org, name, codes) -> Role:
    """
    One of the organisation's own SMS roles, holding exactly `codes` -- and a
    DMS role of the same name holding NOTHING: which records a person sees still
    follows their DMS grant (until SMS has its own territories), what they may
    do only their SMS role.
    """
    twin = name.lower().replace(" ", "_")
    Role.objects.create(
        code=f"dms.custom_{twin}",
        name=name,
        app_id=AppCode.DMS,
        level=RoleLevel.UNIT,
        summary="",
        organization_id=org.id,
    )
    role = Role.objects.create(
        code=f"sms.custom_{twin}",
        name=name,
        app_id=AppCode.SMS,
        level=RoleLevel.ORG,
        summary="",
        organization_id=org.id,
    )
    for code in codes:
        RolePermission.objects.create(role=role, permission=Permission.objects.get(code=code))
    return role


def _person(org, territory, email, role, position):
    user = User.objects.create_user(email=email, password="password123")
    membership = Membership.objects.create(
        user=user, organization=org, status=MembershipStatus.ACTIVE
    )
    # `role`: an SMS role, or a DMS one for somebody who holds DMS alone.
    in_dms = role
    if role.app_id == AppCode.SMS:
        in_dms = Role.objects.get(app_id=AppCode.DMS, organization_id=org.id, name=role.name)
    grant_app_access(
        membership=membership,
        app=AppCode.DMS,
        role=in_dms,
        territories=[territory],
        position=position,
    )
    if role.app_id == AppCode.SMS:
        also_give(membership, "sms", role=role)
    return user


def _tenant_rows(fn):
    """Build rows straight into the tenant database, every territory and person visible."""
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        with territory_scope(None), people_scope(None):
            return fn()
    finally:
        current_tenant_db.reset(token)


@pytest.fixture
def world():
    org = _org()
    dealer_a = add_dealer(organization=org, name="Dealer A")
    dealer_b = add_dealer(organization=org, name="Dealer B")
    manager = add_position(organization=org, name="Service Manager")
    engineer = add_position(organization=org, name="Engineer", reports_to_id=manager.pk)
    keeper = _role(org, "Asset keeper", ASSET_PERMISSIONS)
    viewer = _role(org, "Asset viewer", ["sms.asset.view"])

    people = {
        "keeper_a": _person(org, dealer_a, "keeper.a@example.com", keeper, engineer),
        "peer_a": _person(org, dealer_a, "peer.a@example.com", keeper, engineer),
        "boss_a": _person(org, dealer_a, "boss.a@example.com", keeper, manager),
        "viewer_a": _person(org, dealer_a, "viewer.a@example.com", viewer, manager),
        "keeper_b": _person(org, dealer_b, "keeper.b@example.com", keeper, engineer),
        "rep_a": _person(
            org,
            dealer_a,
            "rep.a@example.com",
            Role.objects.get(app_id=AppCode.DMS, code="dms.sales_representative"),
            engineer,
        ),
    }

    def rows():
        ro = ProductCatalog.all_territories.create(
            shared=True,
            name="RO Plant 1000 LPH", item_code="RO-1000", item_type=ItemType.GOODS
        )
        service = ProductCatalog.all_territories.create(
            shared=True,
            name="Service visit", item_type=ItemType.SERVICE, unit=""
        )
        ProductCatalog.all_territories.create(
            shared=True,
            name="Old RO 250", item_type=ItemType.GOODS, is_active=False
        )
        narang = Customer.all_territories.create(
            territory_id=dealer_a.id,
            created_by_user_id=people["keeper_a"].id,
            name="Narang Plastics",
            shipping_street1="Plot 4",
            shipping_city="Bengaluru",
            shipping_zip_code="560058",
        )
        priya = Contact.all_territories.create(
            territory_id=dealer_a.id,
            created_by_user_id=people["keeper_a"].id,
            first_name="Priya",
            customer=narang,
        )
        return ro, service, narang, priya

    ro, service, narang, priya = _tenant_rows(rows)
    return {
        **people,
        "a": dealer_a,
        "ro": ro,
        "service": service,
        "narang": narang,
        "priya": priya,
        "base": f"/api/v1/orgs/{org.slug}/sms/assets",
    }


def _as(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _new(world, user=None, **body):
    data = {"name": "Narang RO - Peenya", "item_id": str(world["ro"].id)}
    data.setdefault("customer_id", str(world["narang"].id))
    data.update(body)
    return _as(user or world["keeper_a"]).post(f"{world['base']}/", data, format="json")


class TestNewAsset:
    def test_is_filed_at_the_persons_dealership_with_the_companys_shipping_address(self, world):
        response = _new(world, serial_number="RO1K-0042", warranty_expires_on="2099-12-31")

        assert response.status_code == status.HTTP_201_CREATED, response.json()
        body = response.json()
        assert body["territory_id"] == str(world["a"].id)
        assert body["item"] == {
            "id": str(world["ro"].id),
            "name": "RO Plant 1000 LPH",
            "item_code": "RO-1000",
        }
        assert body["customer"]["name"] == "Narang Plastics"
        assert body["party_name"] == "Narang Plastics"
        assert body["address"]["street1"] == "Plot 4"
        assert body["address"]["zip_code"] == "560058"
        assert body["serial_number"] == "RO1K-0042"
        assert body["status"] == "ACTIVE"
        assert body["in_warranty"] is True

    def test_an_expired_warranty_reads_false_and_none_reads_null(self, world):
        expired = _new(world, installed_on="2020-01-01", warranty_expires_on="2021-01-01").json()
        unknown = _new(world, name="No warranty").json()

        assert expired["in_warranty"] is False
        assert unknown["in_warranty"] is None

    def test_a_service_item_is_refused(self, world):
        response = _new(world, item_id=str(world["service"].id))
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_a_taken_serial_number_is_409(self, world):
        _new(world, serial_number="RO1K-0042")
        response = _new(world, name="Copy", serial_number="ro1k-0042")

        assert response.status_code == status.HTTP_409_CONFLICT
        assert response.json()["code"] == "asset_serial_taken"

    def test_needs_a_company_or_a_contact(self, world):
        response = _new(world, customer_id=None)
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_needs_dms_asset_create(self, world):
        assert _new(world, user=world["viewer_a"]).status_code == status.HTTP_403_FORBIDDEN


class TestTheList:
    def test_filters_by_status_and_searches(self, world):
        first = _new(world).json()
        _new(world, name="Hosur RO", serial_number="HOS-1")
        _as(world["keeper_a"]).patch(
            f"{world['base']}/{first['id']}/", {"status": "INACTIVE"}, format="json"
        )
        client = _as(world["keeper_a"])

        active = client.get(f"{world['base']}/", {"status": "ACTIVE"}).json()
        found = client.get(f"{world['base']}/", {"search": "hos-"}).json()
        everything = client.get(f"{world['base']}/").json()

        assert [row["name"] for row in active] == ["Hosur RO"]
        assert [row["name"] for row in found] == ["Hosur RO"]
        assert len(everything) == 2

    def test_a_viewer_sees_it(self, world):
        _new(world)
        response = _as(world["viewer_a"]).get(f"{world['base']}/")
        # The viewer sits above the keeper on the chart.
        assert [row["name"] for row in response.json()] == ["Narang RO - Peenya"]

    def test_somebody_in_dms_alone_is_refused_the_app(self, world):
        refused = _as(world["rep_a"]).get(f"{world['base']}/")
        assert refused.status_code == 403
        assert refused.json()["code"] == "app_not_held"


class TestOneAsset:
    def test_edit_changes_only_what_is_sent(self, world):
        asset = _new(world, serial_number="A-1", notes="Roof").json()
        response = _as(world["keeper_a"]).patch(
            f"{world['base']}/{asset['id']}/", {"city": "Hosur"}, format="json"
        )

        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["address"]["city"] == "Hosur"
        assert body["address"]["street1"] == "Plot 4"
        assert (body["serial_number"], body["notes"]) == ("A-1", "Roof")

    def test_delete(self, world):
        asset = _new(world).json()
        client = _as(world["keeper_a"])

        assert client.delete(f"{world['base']}/{asset['id']}/").status_code == 204
        assert client.get(f"{world['base']}/{asset['id']}/").status_code == 404

    def test_a_viewer_may_not_edit_or_delete(self, world):
        asset = _new(world).json()
        client = _as(world["viewer_a"])
        url = f"{world['base']}/{asset['id']}/"

        assert client.get(url).status_code == 200
        assert client.patch(url, {"notes": "x"}, format="json").status_code == 403
        assert client.delete(url).status_code == 403


class TestWhoSeesIt:
    def test_another_dealerships_asset_does_not_exist_for_you(self, world):
        asset = _new(world).json()
        client = _as(world["keeper_b"])
        url = f"{world['base']}/{asset['id']}/"

        assert client.get(url).status_code == 404
        assert client.patch(url, {"notes": "x"}, format="json").status_code == 404
        assert client.delete(url).status_code == 404
        assert client.get(f"{world['base']}/").json() == []

    def test_a_peers_asset_is_hidden_and_the_boss_sees_it(self, world):
        asset = _new(world).json()

        assert _as(world["peer_a"]).get(f"{world['base']}/{asset['id']}/").status_code == 404
        assert _as(world["boss_a"]).get(f"{world['base']}/{asset['id']}/").status_code == 200


class TestThePickers:
    def test_items_are_active_goods_only(self, world):
        rows = _as(world["keeper_a"]).get(f"{world['base']}/choices/item/").json()
        assert rows == [
            {"id": str(world["ro"].id), "name": "RO Plant 1000 LPH", "item_code": "RO-1000",
             "unit": "nos"},
        ]

    def test_a_company_brings_its_shipping_address(self, world):
        rows = _as(world["keeper_a"]).get(
            f"{world['base']}/choices/customer/", {"search": "nara"}
        ).json()
        assert [row["name"] for row in rows] == ["Narang Plastics"]
        assert rows[0]["shipping_address"]["street1"] == "Plot 4"

    def test_a_contact_brings_its_company(self, world):
        rows = _as(world["keeper_a"]).get(f"{world['base']}/choices/contact/").json()
        assert rows == [
            {
                "id": str(world["priya"].id),
                "name": "Priya",
                "customer": {"id": str(world["narang"].id), "name": "Narang Plastics"},
            }
        ]

    def test_another_dealerships_companies_are_not_offered(self, world):
        rows = _as(world["keeper_b"]).get(f"{world['base']}/choices/customer/").json()
        assert rows == []

    def test_an_unknown_picker_is_404(self, world):
        assert _as(world["keeper_a"]).get(f"{world['base']}/choices/x/").status_code == 404

    def test_need_dms_asset_view(self, world):
        assert _as(world["rep_a"]).get(f"{world['base']}/choices/item/").status_code == 403
