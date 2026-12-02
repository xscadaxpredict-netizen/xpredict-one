"""
DMS -> ITEMS (the owner, 2026-11-27): the Product Catalog as DMS's item list.

Through the endpoints (owner only for now -- `dms.item.*` is held by no role):
new items, the optional unique code, edit, inactive/active, and the quote
picker. Through the services: Items' sharing default -- the organisation's
items are Public: Read (everyone sees them, only the organisation changes
them), a territory's are Private (its part of the tree).
"""

from __future__ import annotations

import uuid

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from config.routers import current_tenant_db
from conftest import TEST_TENANT_ALIAS, a_customer, add_dealer
from core.accounts.models import User
from core.billing.models import AppSubscription, SubscriptionStatus
from core.organizations.models import (
    Membership,
    MembershipStatus,
    Organization,
    OrganizationStatus,
)
from core.organizations.services import grant_app_access
from core.permissions.models import AppCode, Role
from products.dms.sales import services
from products.dms.sales.models import Enquiry, ProductCatalog
from shared.base_models import allowed_territories, people_scope, territory_scope
from shared.exceptions import AuthorizationError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


@pytest.fixture
def world():
    org = Organization.objects.create(
        name="Items Org",
        slug="items-org",
        db_name=TEST_TENANT_ALIAS,
        db_host="127.0.0.1",
        db_port=3306,
        status=OrganizationStatus.ACTIVE,
    )
    AppSubscription.objects.create(
        organization=org, app_id=AppCode.DMS, status=SubscriptionStatus.ACTIVE
    )
    owner = User.objects.create_user(email="owner@items.test", password="password123")
    Membership.objects.create(
        user=owner, organization=org, status=MembershipStatus.ACTIVE, is_owner=True
    )
    dealer_a = add_dealer(organization=org, name="Dealer A")
    dealer_b = add_dealer(organization=org, name="Dealer B")
    rep = User.objects.create_user(email="rep@items.test", password="password123")
    membership = Membership.objects.create(
        user=rep, organization=org, status=MembershipStatus.ACTIVE
    )
    grant_app_access(
        membership=membership,
        app=AppCode.DMS,
        role=Role.objects.get(app_id=AppCode.DMS, code="dms.sales_representative"),
        territories=[dealer_a],
    )
    return {
        "org": org,
        "owner": owner,
        "rep": rep,
        "a": dealer_a,
        "b": dealer_b,
        "base": f"/api/v1/orgs/{org.slug}/dms/sales",
    }


def _as(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


PUMP = {
    "name": "Dosing Pump 6 LPH",
    "item_code": "itm-0007",
    "unit": "nos",
    "hsn": "841381",
    "base_price": "14200.00",
    "gst_rate": "18",
    "sales_description": "Electronic diaphragm dosing pump",
}


class TestNewItem:
    def test_the_organisation_s_item_is_company_wide(self, world):
        resp = _as(world["owner"]).post(f"{world['base']}/items/", PUMP, format="json")

        assert resp.status_code == status.HTTP_201_CREATED, resp.content
        body = resp.json()
        assert body["item_code"] == "itm-0007"
        assert body["item_type"] == "GOODS"
        assert body["unit"] == "nos"
        assert body["sales_description"] == "Electronic diaphragm dosing pump"
        # Sales information on by default; purchase information off.
        assert (body["is_sellable"], body["is_purchasable"]) == (True, False)
        assert "specs" not in body and "type" not in body
        assert body["is_active"] is True
        # Filed at the organisation: no territory, shown under its name.
        assert body["unit_id"] is None
        assert body["territory_name"] == "Items Org"
        assert body["quote_count"] == 0

    def test_the_code_is_optional(self, world):
        client = _as(world["owner"])
        first = client.post(f"{world['base']}/items/", {**PUMP, "item_code": ""}, format="json")
        second = client.post(
            f"{world['base']}/items/", {**PUMP, "name": "Other", "item_code": ""}, format="json"
        )

        assert first.status_code == second.status_code == status.HTTP_201_CREATED
        assert first.json()["item_code"] is None

    def test_a_code_given_is_unique_in_any_case(self, world):
        client = _as(world["owner"])
        client.post(f"{world['base']}/items/", PUMP, format="json")

        again = client.post(
            f"{world['base']}/items/", {**PUMP, "item_code": "ITM-0007"}, format="json"
        )

        assert again.status_code == status.HTTP_409_CONFLICT
        assert again.json()["code"] == "item_code_taken"

    @pytest.mark.parametrize(
        ("field", "value"), [("name", "  "), ("unit", "bucket"), ("item_type", "GADGET")]
    )
    def test_refuses_what_the_lists_do_not_have(self, world, field, value):
        resp = _as(world["owner"]).post(
            f"{world['base']}/items/", {**PUMP, field: value}, format="json"
        )

        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


class TestEditAndStatus:
    def test_edit_changes_the_item(self, world):
        client = _as(world["owner"])
        item = client.post(f"{world['base']}/items/", PUMP, format="json").json()

        resp = client.patch(
            f"{world['base']}/items/{item['id']}/",
            {"base_price": "15000"},
            format="json",
        )

        assert resp.status_code == status.HTTP_200_OK, resp.content
        assert resp.json()["base_price"] == "15000.00"
        assert resp.json()["name"] == "Dosing Pump 6 LPH"  # untouched

    def test_an_inactive_item_leaves_the_quote_picker_and_comes_back(self, world):
        client = _as(world["owner"])
        item = client.post(f"{world['base']}/items/", PUMP, format="json").json()
        status_url = f"{world['base']}/items/{item['id']}/status/"

        off = client.post(status_url, {"active": False}, format="json")
        picker = client.get(f"{world['base']}/products/").json()

        assert off.json()["is_active"] is False
        assert item["id"] not in {p["id"] for p in picker}
        # Still in Items, marked inactive.
        listed = {i["id"]: i["is_active"] for i in client.get(f"{world['base']}/items/").json()}
        assert listed[item["id"]] is False

        client.post(status_url, {"active": True}, format="json")
        assert item["id"] in {p["id"] for p in client.get(f"{world['base']}/products/").json()}


class TestSalesAndPurchaseInformation:
    """As in Zoho (2026-11-27): each switched on or off -- at least one -- with its price."""

    def test_neither_is_refused(self, world):
        resp = _as(world["owner"]).post(
            f"{world['base']}/items/",
            {**PUMP, "is_sellable": False, "is_purchasable": False},
            format="json",
        )

        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert resp.json()["code"] == "item_neither_sold_nor_bought"

    def test_a_sellable_item_needs_its_selling_price(self, world):
        payload = {key: value for key, value in PUMP.items() if key != "base_price"}

        resp = _as(world["owner"]).post(f"{world['base']}/items/", payload, format="json")

        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert resp.json()["code"] == "selling_price_missing"

    def test_a_purchasable_item_needs_its_cost_price(self, world):
        resp = _as(world["owner"]).post(
            f"{world['base']}/items/", {**PUMP, "is_purchasable": True}, format="json"
        )

        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert resp.json()["code"] == "cost_price_missing"

    def test_both_with_their_own_descriptions(self, world):
        resp = _as(world["owner"]).post(
            f"{world['base']}/items/",
            {
                **PUMP,
                "is_purchasable": True,
                "cost_price": "9000",
                "purchase_description": "From Prominent, 2-week lead time",
            },
            format="json",
        )

        assert resp.status_code == status.HTTP_201_CREATED, resp.content
        body = resp.json()
        assert body["cost_price"] == "9000.00"
        assert body["purchase_description"] == "From Prominent, 2-week lead time"
        assert body["sales_description"] == "Electronic diaphragm dosing pump"

    def test_a_purchase_only_item_is_never_quoted(self, world):
        client = _as(world["owner"])
        raw = client.post(
            f"{world['base']}/items/",
            {
                "name": "Raw membrane sheet",
                "unit": "metre",
                "is_sellable": False,
                "is_purchasable": True,
                "cost_price": "120",
            },
            format="json",
        ).json()

        picker = {p["id"] for p in client.get(f"{world['base']}/products/").json()}
        listed = {i["id"] for i in client.get(f"{world['base']}/items/").json()}

        assert raw["id"] in listed
        assert raw["id"] not in picker

    def test_switching_sales_off_takes_it_out_of_the_quote_picker(self, world):
        client = _as(world["owner"])
        item = client.post(f"{world['base']}/items/", PUMP, format="json").json()

        resp = client.patch(
            f"{world['base']}/items/{item['id']}/",
            {"is_sellable": False, "is_purchasable": True, "cost_price": "9000"},
            format="json",
        )

        assert resp.status_code == status.HTTP_200_OK, resp.content
        assert item["id"] not in {p["id"] for p in client.get(f"{world['base']}/products/").json()}

    def test_the_database_refuses_neither_too(self, world):
        from django.db import IntegrityError, transaction

        token = current_tenant_db.set(TEST_TENANT_ALIAS)
        try:
            with territory_scope(None), people_scope(None):
                with pytest.raises(IntegrityError), transaction.atomic(using=TEST_TENANT_ALIAS):
                    ProductCatalog.objects.create(
                        name="Nothing", is_sellable=False, is_purchasable=False
                    )
        finally:
            current_tenant_db.reset(token)


class TestPermissions:
    def test_a_rep_cannot_open_items_but_still_quotes_from_them(self, world):
        _as(world["owner"]).post(f"{world['base']}/items/", PUMP, format="json")
        rep = _as(world["rep"])

        assert rep.get(f"{world['base']}/items/").status_code == status.HTTP_403_FORBIDDEN
        assert rep.post(f"{world['base']}/items/", PUMP, format="json").status_code == 403
        picker = rep.get(f"{world['base']}/products/")
        assert picker.status_code == status.HTTP_200_OK
        assert [p["name"] for p in picker.json()] == ["Dosing Pump 6 LPH"]


class TestTheSharingDefault:
    """Fixed until the Sharing tab: organisation's items Public: Read, a territory's Private."""

    def _tenant(self):
        return current_tenant_db.set(TEST_TENANT_ALIAS)

    def test_a_dealers_item_is_private_and_the_organisations_is_seen_by_all(self, world):
        token = self._tenant()
        try:
            with territory_scope(None), people_scope(None):
                company = services.create_item(
                    territory_id=None, actor_user_id=uuid.uuid4(), name="Customer", base_price=1
                )
                own = services.create_item(
                    territory_id=world["a"].pk, actor_user_id=uuid.uuid4(), name="A's", base_price=1
                )
            scope = allowed_territories.set(frozenset({world["b"].pk}))
            try:
                seen_by_b = set(ProductCatalog.objects.values_list("id", flat=True))
            finally:
                allowed_territories.reset(scope)
        finally:
            current_tenant_db.reset(token)

        assert company.id in seen_by_b
        assert own.id not in seen_by_b

    def test_only_the_organisation_changes_its_items(self, world):
        token = self._tenant()
        try:
            with territory_scope(None), people_scope(None):
                company = services.create_item(
                    territory_id=None, actor_user_id=uuid.uuid4(), name="Customer", base_price=1
                )
            scope = allowed_territories.set(frozenset({world["a"].pk}))
            try:
                with pytest.raises(AuthorizationError) as refused:
                    services.update_item(
                        item_id=company.id,
                        actor_user_id=uuid.uuid4(),
                        organisation_level=False,
                        base_price=2,
                    )
                own = services.create_item(
                    territory_id=world["a"].pk, actor_user_id=uuid.uuid4(), name="A's", base_price=1
                )
                services.update_item(
                    item_id=own.id,
                    actor_user_id=uuid.uuid4(),
                    organisation_level=False,
                    base_price=2,
                )
            finally:
                allowed_territories.reset(scope)
        finally:
            current_tenant_db.reset(token)

        assert refused.value.code == "item_is_the_organisations"


class TestQuoteLinesCarryTheUnit:
    def test_a_line_keeps_its_items_unit(self, world):
        client = _as(world["owner"])
        item = client.post(
            f"{world['base']}/items/", {**PUMP, "unit": "set"}, format="json"
        ).json()
        token = current_tenant_db.set(TEST_TENANT_ALIAS)
        try:
            with territory_scope(None), people_scope(None):
                enquiry = Enquiry.objects.create(
                    territory_id=world["a"].pk,
                    enquiry_no=f"ENQ/T/{uuid.uuid4().hex[:8]}",
                    customer=a_customer(world["a"].pk),
                )
                services.save_quotation(
                    enquiry_id=enquiry.id,
                    actor_user_id=uuid.uuid4(),
                    quote_data={
                        "type": "STANDARD",
                        "title": "Pump",
                        "status": "DRAFT",
                        "terms": "",
                        "from_details": {},
                        "to_details": {},
                        "selected_bank_id": None,
                        "items": [
                            {
                                "product_id": item["id"],
                                "description": "Pump",
                                "base_price": 14200,
                                "margin": 0,
                                "gst_rate": 18,
                                "quantity": 2,
                            }
                        ],
                    },
                )
                line = enquiry.quotations.get().items.get()
        finally:
            current_tenant_db.reset(token)

        assert line.unit == "set"
        listed = {i["id"]: i["quote_count"] for i in client.get(f"{world['base']}/items/").json()}
        assert listed[item["id"]] == 1


class TestTheUnit:
    """Required for goods, optional for a service (the owner, 2026-11-27)."""

    def test_goods_need_a_unit(self, world):
        resp = _as(world["owner"]).post(
            f"{world['base']}/items/", {**PUMP, "unit": ""}, format="json"
        )

        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert resp.json()["code"] == "unit_missing"

    def test_a_service_may_have_none(self, world):
        resp = _as(world["owner"]).post(
            f"{world['base']}/items/",
            {**PUMP, "item_code": "", "item_type": "SERVICE", "unit": ""},
            format="json",
        )

        assert resp.status_code == status.HTTP_201_CREATED, resp.content
        assert resp.json()["unit"] == ""

    def test_a_service_with_no_unit_cannot_become_goods_without_one(self, world):
        client = _as(world["owner"])
        item = client.post(
            f"{world['base']}/items/",
            {**PUMP, "item_type": "SERVICE", "unit": ""},
            format="json",
        ).json()

        resp = client.patch(
            f"{world['base']}/items/{item['id']}/", {"item_type": "GOODS"}, format="json"
        )

        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert resp.json()["code"] == "unit_missing"


class TestTrackInventory:
    """
    TRACK INVENTORY, as in Zoho with no accounts (the owner, 2026-11-27): goods
    only, an opening stock fixed once saved, a reorder point; one count per
    item; stock on hand is the opening stock until movements are decided.
    """

    def _new(self, world, **extra):
        return _as(world["owner"]).post(f"{world['base']}/items/", {**PUMP, **extra}, format="json")

    def test_an_item_is_untracked_by_default(self, world):
        body = self._new(world).json()

        assert body["track_inventory"] is False
        assert (body["opening_stock"], body["reorder_point"], body["stock_on_hand"]) == (
            None,
            None,
            None,
        )

    def test_tracking_takes_an_opening_stock_and_a_reorder_point(self, world):
        resp = self._new(world, track_inventory=True, opening_stock="25", reorder_point="5")

        assert resp.status_code == status.HTTP_201_CREATED, resp.content
        body = resp.json()
        assert body["track_inventory"] is True
        assert body["opening_stock"] == "25.00"
        assert body["reorder_point"] == "5.00"
        assert body["stock_on_hand"] == "25.00"

    def test_no_opening_stock_given_means_zero(self, world):
        body = self._new(world, track_inventory=True).json()

        assert body["opening_stock"] == "0.00"

    def test_an_untracked_item_keeps_no_stock_figures(self, world):
        body = self._new(world, opening_stock="25", reorder_point="5").json()

        assert (body["opening_stock"], body["reorder_point"]) == (None, None)

    def test_a_service_is_never_tracked(self, world):
        resp = self._new(world, item_type="SERVICE", unit="visit", track_inventory=True)

        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert resp.json()["code"] == "inventory_for_goods_only"

    def test_a_negative_opening_stock_is_refused(self, world):
        resp = self._new(world, track_inventory=True, opening_stock="-1")

        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_the_opening_stock_is_fixed_once_saved(self, world):
        client = _as(world["owner"])
        item = self._new(world, track_inventory=True, opening_stock="25").json()
        url = f"{world['base']}/items/{item['id']}/"

        changed = client.patch(url, {"opening_stock": "30"}, format="json")
        same = client.patch(url, {"opening_stock": "25", "reorder_point": "8"}, format="json")

        assert changed.status_code == status.HTTP_409_CONFLICT
        assert changed.json()["code"] == "opening_stock_fixed"
        # Sending the same figure back (a whole form) is fine; the reorder point moves.
        assert same.status_code == status.HTTP_200_OK, same.content
        assert (same.json()["opening_stock"], same.json()["reorder_point"]) == ("25.00", "8.00")

    def test_tracking_can_start_on_edit_and_then_stays_on(self, world):
        client = _as(world["owner"])
        item = self._new(world).json()
        url = f"{world['base']}/items/{item['id']}/"

        on = client.patch(url, {"track_inventory": True, "opening_stock": "12"}, format="json")
        off = client.patch(url, {"track_inventory": False}, format="json")

        assert on.json()["opening_stock"] == "12.00"
        assert off.status_code == status.HTTP_409_CONFLICT
        assert off.json()["code"] == "inventory_tracking_stays_on"

    def test_a_tracked_item_cannot_become_a_service(self, world):
        client = _as(world["owner"])
        item = self._new(world, track_inventory=True).json()

        resp = client.patch(
            f"{world['base']}/items/{item['id']}/",
            {"item_type": "SERVICE", "unit": "visit"},
            format="json",
        )

        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        assert resp.json()["code"] == "inventory_for_goods_only"

    @pytest.mark.parametrize(
        "fields",
        [
            {"track_inventory": True, "item_type": "SERVICE", "opening_stock": 1},
            {"track_inventory": True, "opening_stock": None},
            {"track_inventory": False, "opening_stock": 1},
        ],
    )
    def test_the_database_refuses_what_the_rules_refuse(self, world, fields):
        from django.db import IntegrityError, transaction

        token = current_tenant_db.set(TEST_TENANT_ALIAS)
        try:
            with territory_scope(None), people_scope(None):
                with pytest.raises(IntegrityError), transaction.atomic(using=TEST_TENANT_ALIAS):
                    ProductCatalog.objects.create(name="Stocked", **fields)
        finally:
            current_tenant_db.reset(token)
