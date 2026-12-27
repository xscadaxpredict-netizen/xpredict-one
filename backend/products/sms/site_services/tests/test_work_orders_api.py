"""
Services -> Work Orders, step 2 (the owner, 2026-12-02): the endpoints and
their permissions.

`sms/work-orders/` lists and makes one directly, `work-orders/<id>/`
reads, edits and deletes, `work-orders/<id>/status/` moves one along,
`requests/<id>/convert/` makes one from a request, `work-orders/choices/<asset|
customer|contact|item>/` feeds the form. `sms.work_order.*` are held by NO
built-in role -- the owner alone at first -- so these tests give them through an
organisation's own roles.

Pinned: each method's permission (403) -- cancelling is `sms.work_order.cancel`,
every other move `sms.work_order.update`, converting needs the request's view
and `sms.work_order.create`; the territory wall and the people test (404, never
403); the services' refusals reaching the client as 422 / 409; the record's
shape (number, request, assets, address, services & parts with amounts,
history); a request shows its live work order.
"""

from __future__ import annotations

import uuid

import pytest
from rest_framework import status

from conftest import TEST_TENANT_ALIAS, add_dealer
from core.organizations.services import add_position
from products.shared.models import Contact, Customer, ItemType, ProductCatalog
from products.sms.site_services import services
from products.sms.site_services.tests.test_requests_api import (
    REQUEST_PERMISSIONS,
    _as,
    _org,
    _person,
    _role,
    _tenant_rows,
)

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

WORK_ORDER_PERMISSIONS = [
    "sms.work_order.view",
    "sms.work_order.create",
    "sms.work_order.update",
    "sms.work_order.delete",
    "sms.work_order.cancel",
]


@pytest.fixture
def world():
    org = _org()
    dealer_a = add_dealer(organization=org, name="Dealer A", code="DLA")
    dealer_b = add_dealer(organization=org, name="Dealer B", code="DLB")
    manager = add_position(organization=org, name="Service Manager")
    engineer = add_position(organization=org, name="Engineer", reports_to_id=manager.pk)
    coordinator = _role(org, "Coordinator", WORK_ORDER_PERMISSIONS + REQUEST_PERMISSIONS)
    no_cancel = _role(org, "Planner", ["sms.work_order.view", "sms.work_order.update"])
    viewer = _role(org, "Work viewer", ["sms.work_order.view"])
    requests_only = _role(org, "Request desk", REQUEST_PERMISSIONS)

    people = {
        "coord_a": _person(org, dealer_a, "coord.a@example.com", coordinator, engineer, "Meena"),
        "peer_a": _person(org, dealer_a, "peer.a@example.com", coordinator, engineer),
        "boss_a": _person(org, dealer_a, "boss.a@example.com", coordinator, manager),
        "planner_a": _person(org, dealer_a, "planner.a@example.com", no_cancel, manager),
        "viewer_a": _person(org, dealer_a, "viewer.a@example.com", viewer, manager),
        "desk_a": _person(org, dealer_a, "desk.a@example.com", requests_only, engineer),
        "coord_b": _person(org, dealer_b, "coord.b@example.com", coordinator, engineer),
    }
    coord_id = people["coord_a"].id

    def rows():
        ro = ProductCatalog.all_territories.create(
            shared=True,
            name="RO Plant 1000 LPH", item_type=ItemType.GOODS
        )
        cartridge = ProductCatalog.all_territories.create(
            shared=True,
            name="Filter cartridge", item_type=ItemType.GOODS, base_price=450
        )
        labour = ProductCatalog.all_territories.create(
            shared=True,
            name="Labour", item_type=ItemType.SERVICE, base_price=800
        )
        narang = Customer.all_territories.create(
            territory_id=dealer_a.id, created_by_user_id=coord_id, name="Narang Plastics",
            shipping_city="Bengaluru",
        )
        Contact.all_territories.create(
            territory_id=dealer_a.id, created_by_user_id=coord_id, first_name="Priya",
            customer=narang, is_primary=True,
        )
        machine = services.create_asset(
            territory_id=dealer_a.id, actor_user_id=coord_id, item_id=ro.id,
            customer_id=narang.id, name="Narang RO - Peenya", city="Peenya",
        )
        return narang, machine, cartridge, labour

    narang, machine, cartridge, labour = _tenant_rows(rows)
    base = f"/api/v1/orgs/{org.slug}/sms"
    return {
        **people,
        "a": dealer_a,
        "narang": narang,
        "machine": machine,
        "cartridge": cartridge,
        "labour": labour,
        "wo": f"{base}/work-orders",
        "requests": f"{base}/requests",
    }


def _make(world, user=None, **body):
    data = {"summary": "Quarterly service", "asset_ids": [str(world["machine"].id)]}
    data.update(body)
    return _as(user or world["coord_a"]).post(f"{world['wo']}/", data, format="json")


def _move(world, user, work_order_id, to, reason=""):
    return _as(user).post(
        f"{world['wo']}/{work_order_id}/status/", {"status": to, "reason": reason}, format="json"
    )


class TestMakingOne:
    def test_directly_with_services_and_parts(self, world):
        response = _make(
            world,
            priority="HIGH",
            items=[
                {"product_id": str(world["cartridge"].id), "quantity": 2, "gst_rate": "18"},
                {
                    "product_id": str(world["labour"].id),
                    "description": "Two hours",
                    "quantity": 1,
                    "gst_rate": "0",
                },
            ],
        )

        assert response.status_code == status.HTTP_201_CREATED, response.json()
        body = response.json()
        assert body["wo_no"].startswith("WO/DLA/")
        assert body["request"] is None
        assert body["customer"]["name"] == "Narang Plastics"
        assert body["address"]["city"] == "Peenya"
        assert [line["item_name"] for line in body["items"]] == ["Filter cartridge", "Labour"]
        assert body["amount"] == 1862.0  # 2 x 450 x 1.18 + 800
        assert body["created_by_name"] == "Meena"
        assert [h["to"] for h in body["history"]] == ["NEW"]

    def test_by_converting_a_request(self, world):
        raised = _as(world["coord_a"]).post(
            f"{world['requests']}/",
            {"summary": "RO leaking", "asset_ids": [str(world["machine"].id)]},
            format="json",
        ).json()

        response = _as(world["coord_a"]).post(f"{world['requests']}/{raised['id']}/convert/")

        assert response.status_code == status.HTTP_201_CREATED, response.json()
        body = response.json()
        assert body["request"] == {
            "id": raised["id"],
            "request_no": raised["request_no"],
            "in_sight": True,
        }
        assert body["summary"] == "RO leaking"
        # The request now shows it, and follows it.
        request_now = _as(world["coord_a"]).get(f"{world['requests']}/{raised['id']}/").json()
        assert request_now["status"] == "IN_PROGRESS"
        assert request_now["work_order"]["wo_no"] == body["wo_no"]
        again = _as(world["coord_a"]).post(f"{world['requests']}/{raised['id']}/convert/")
        assert again.status_code == status.HTTP_409_CONFLICT

    def test_converting_sends_the_filled_in_form(self, world):
        # The owner, 2026-12-04: New Work Order filled in from the request.
        raised = _as(world["coord_a"]).post(
            f"{world['requests']}/",
            {"summary": "RO leaking", "asset_ids": [str(world["machine"].id)]},
            format="json",
        ).json()
        url = f"{world['requests']}/{raised['id']}/convert/"

        response = _as(world["coord_a"]).post(
            url,
            {
                "summary": "Replace the membrane",
                "customer_id": raised["customer"]["id"],
                "asset_ids": [str(world["machine"].id)],
                "items": [{"product_id": str(world["labour"].id), "quantity": 1}],
            },
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED, response.json()
        body = response.json()
        assert body["summary"] == "Replace the membrane"
        assert [line["item_name"] for line in body["items"]] == ["Labour"]
        assert body["request"]["id"] == raised["id"]

    def test_converting_for_another_customer_is_409(self, world):
        raised = _as(world["coord_a"]).post(
            f"{world['requests']}/",
            {"summary": "RO leaking", "asset_ids": [str(world["machine"].id)]},
            format="json",
        ).json()
        # Any customer but the request's is refused, before it is even looked up.
        response = _as(world["coord_a"]).post(
            f"{world['requests']}/{raised['id']}/convert/",
            {"summary": "x", "customer_id": str(uuid.uuid4())},
            format="json",
        )
        assert response.status_code == status.HTTP_409_CONFLICT
        assert response.json()["code"] == "customer_locked"

    def test_a_line_with_no_item_is_422(self, world):
        # Every line is an item (2026-12-03), even one with a description.
        for line in ({"quantity": 1}, {"description": "Labour", "quantity": 1}):
            response = _make(world, items=[line])
            assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_each_line_says_service_or_part_as_its_item_is(self, world):
        response = _make(
            world,
            items=[
                {"product_id": str(world["cartridge"].id), "quantity": 1},
                {"product_id": str(world["labour"].id), "line_type": "PART", "quantity": 1},
            ],
        )
        assert response.status_code == status.HTTP_201_CREATED, response.json()
        assert [line["line_type"] for line in response.json()["items"]] == [
            "PART",  # the cartridge is a Goods item
            "SERVICE",  # Labour is a Service item, whatever was sent
        ]


class TestPermissions:
    def test_making_one_needs_create(self, world):
        assert _make(world, user=world["viewer_a"]).status_code == status.HTTP_403_FORBIDDEN

    def test_converting_needs_create_and_the_requests_view(self, world):
        raised = _as(world["coord_a"]).post(
            f"{world['requests']}/",
            {"summary": "RO leaking", "asset_ids": [str(world["machine"].id)]},
            format="json",
        ).json()
        # The request desk holds the request permissions but cannot make work
        # orders: refused before anything is looked up.
        refused = _as(world["desk_a"]).post(f"{world['requests']}/{raised['id']}/convert/")
        assert refused.status_code == status.HTTP_403_FORBIDDEN

    def test_cancelling_needs_cancel_every_other_move_update(self, world):
        made = _make(world)
        work_order_id = made.json()["id"]
        # The planner (a manager above the maker) moves it along but cannot cancel.
        assert _move(world, world["planner_a"], work_order_id, "COMPLETED").status_code == 200
        cancel = _move(world, world["planner_a"], work_order_id, "CANCELLED", "Postponed")
        assert cancel.status_code == status.HTTP_403_FORBIDDEN
        view_only = _move(world, world["viewer_a"], work_order_id, "COMPLETED")
        assert view_only.status_code == status.HTTP_403_FORBIDDEN

    def test_editing_and_deleting_need_their_own(self, world):
        work_order_id = _make(world).json()["id"]
        url = f"{world['wo']}/{work_order_id}/"
        assert (
            _as(world["viewer_a"]).patch(url, {"summary": "x"}, format="json").status_code
            == status.HTTP_403_FORBIDDEN
        )
        assert _as(world["planner_a"]).delete(url).status_code == status.HTTP_403_FORBIDDEN
        assert _as(world["coord_a"]).delete(url).status_code == status.HTTP_204_NO_CONTENT


class TestWhoSeesIt:
    def test_a_peers_and_another_dealers_are_not_found(self, world):
        work_order_id = _make(world).json()["id"]
        url = f"{world['wo']}/{work_order_id}/"

        assert _as(world["boss_a"]).get(url).status_code == status.HTTP_200_OK
        assert _as(world["peer_a"]).get(url).status_code == status.HTTP_404_NOT_FOUND
        assert _as(world["coord_b"]).get(url).status_code == status.HTTP_404_NOT_FOUND
        assert _as(world["coord_b"]).get(f"{world['wo']}/").json() == []


class TestStates:
    def test_cancel_needs_a_reason_and_wrong_moves_are_409(self, world):
        work_order_id = _make(world).json()["id"]
        no_reason = _move(world, world["coord_a"], work_order_id, "CANCELLED")
        assert no_reason.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
        # Nobody starts one by hand (2026-12-03).
        wrong = _move(world, world["coord_a"], work_order_id, "IN_PROGRESS")
        assert wrong.status_code == status.HTTP_409_CONFLICT

    def test_a_finished_one_is_not_deleted(self, world):
        work_order_id = _make(world).json()["id"]
        _move(world, world["coord_a"], work_order_id, "COMPLETED")
        refused = _as(world["coord_a"]).delete(f"{world['wo']}/{work_order_id}/")
        assert refused.status_code == status.HTTP_409_CONFLICT


class TestPickers:
    def test_the_form_finds_what_it_needs_on_the_work_orders_own_permissions(self, world):
        items = _as(world["coord_a"]).get(f"{world['wo']}/choices/item/?search=filter")
        assert items.status_code == status.HTTP_200_OK
        assert [row["name"] for row in items.json()] == ["Filter cartridge"]
        # Items come with prices: not to somebody who only sees work orders (2026-12-26).
        assert _as(world["viewer_a"]).get(f"{world['wo']}/choices/item/").status_code == 403
        assets = _as(world["viewer_a"]).get(f"{world['wo']}/choices/asset/")
        # The viewer is a manager above the asset's maker, so sees it.
        assert [row["name"] for row in assets.json()] == ["Narang RO - Peenya"]
        assert _as(world["viewer_a"]).get(f"{world['wo']}/choices/nope/").status_code == 404


class TestCustomerFirst:
    def test_the_machine_picker_lists_only_the_picked_customers(self, world):
        url = f"{world['wo']}/choices/asset/"
        mine = _as(world["coord_a"]).get(f"{url}?customer_id={world['narang'].id}")
        assert [row["name"] for row in mine.json()] == ["Narang RO - Peenya"]
        other = _tenant_rows(
            lambda: Customer.all_territories.create(
                territory_id=world["a"].id,
                created_by_user_id=world["coord_a"].id,
                name="Someone else",
            )
        )
        none = _as(world["coord_a"]).get(f"{url}?customer_id={other.id}")
        assert none.json() == []
