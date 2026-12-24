"""
Services -> Requests, step 2 (the owner, 2026-12-01): the endpoints and their
permissions.

`sms/requests/` lists and raises, `requests/<id>/` reads, edits and
deletes, `requests/<id>/status/` moves one along, `requests/choices/<asset|
customer|contact>/` feeds the form. `sms.request.*` are held by NO built-in role
-- the owner alone at first -- so these tests give them through an
organisation's own roles.

Pinned: each method's permission (403) -- cancelling is `sms.request.cancel`,
every other move `sms.request.update`; the territory wall and the people test
(404, never 403); the services' refusals reaching the client as 422 / 409; the
record's shape (number, assets, address, history with names, overdue).
"""

from __future__ import annotations

import datetime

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
from products.sms.site_services import services
from products.sms.site_services.models import ServiceRequest
from shared.base_models import people_scope, territory_scope

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

REQUEST_PERMISSIONS = [
    "sms.request.view",
    "sms.request.create",
    "sms.request.update",
    "sms.request.delete",
    "sms.request.cancel",
]


def _org() -> Organization:
    org = Organization.objects.create(
        name="Requests Api Org",
        slug="requests-api-org",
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


def _person(org, territory, email, role, position, first_name=""):
    user = User.objects.create_user(email=email, password="password123", first_name=first_name)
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
    token = current_tenant_db.set(TEST_TENANT_ALIAS)
    try:
        with territory_scope(None), people_scope(None):
            return fn()
    finally:
        current_tenant_db.reset(token)


@pytest.fixture
def world():
    org = _org()
    dealer_a = add_dealer(organization=org, name="Dealer A", code="DLA")
    dealer_b = add_dealer(organization=org, name="Dealer B", code="DLB")
    manager = add_position(organization=org, name="Service Manager")
    engineer = add_position(organization=org, name="Engineer", reports_to_id=manager.pk)
    desk = _role(org, "Service desk", REQUEST_PERMISSIONS)
    no_cancel = _role(org, "Service helper", ["sms.request.view", "sms.request.update"])
    viewer = _role(org, "Request viewer", ["sms.request.view"])

    people = {
        "desk_a": _person(org, dealer_a, "desk.a@example.com", desk, engineer, "Meena"),
        "peer_a": _person(org, dealer_a, "peer.a@example.com", desk, engineer),
        "boss_a": _person(org, dealer_a, "boss.a@example.com", desk, manager),
        "helper_a": _person(org, dealer_a, "helper.a@example.com", no_cancel, manager),
        "viewer_a": _person(org, dealer_a, "viewer.a@example.com", viewer, manager),
        "desk_b": _person(org, dealer_b, "desk.b@example.com", desk, engineer),
        "rep_a": _person(
            org,
            dealer_a,
            "rep.a@example.com",
            Role.objects.get(app_id=AppCode.DMS, code="dms.sales_representative"),
            engineer,
        ),
    }
    desk_id = people["desk_a"].id

    def rows():
        ro = ProductCatalog.all_territories.create(
            shared=True,
            name="RO Plant 1000 LPH", item_type=ItemType.GOODS
        )
        narang = Customer.all_territories.create(
            territory_id=dealer_a.id, created_by_user_id=desk_id, name="Narang Plastics",
            shipping_city="Bengaluru",
        )
        priya = Contact.all_territories.create(
            territory_id=dealer_a.id, created_by_user_id=desk_id, first_name="Priya",
            customer=narang, is_primary=True,
        )
        machine = services.create_asset(
            territory_id=dealer_a.id, actor_user_id=desk_id, item_id=ro.id,
            customer_id=narang.id, contact_id=priya.id, name="Narang RO - Peenya",
            serial_number="RO1K-0042", street1="Unit 2", city="Peenya",
        )
        return narang, priya, machine

    narang, priya, machine = _tenant_rows(rows)
    return {
        **people,
        "a": dealer_a,
        "narang": narang,
        "priya": priya,
        "machine": machine,
        "base": f"/api/v1/orgs/{org.slug}/sms/requests",
    }


def _as(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _raise(world, user=None, **body):
    data = {"summary": "RO not producing water", "asset_ids": [str(world["machine"].id)]}
    data.update(body)
    return _as(user or world["desk_a"]).post(f"{world['base']}/", data, format="json")


def _move(world, user, request_id, to, reason=""):
    return _as(user).post(
        f"{world['base']}/{request_id}/status/", {"status": to, "reason": reason}, format="json"
    )


class TestRaiseARequest:
    def test_picking_the_asset_fills_the_customer_and_address(self, world):
        response = _raise(world, raised_via="WHATSAPP", priority="HIGH")

        assert response.status_code == status.HTTP_201_CREATED, response.json()
        body = response.json()
        assert body["request_no"].startswith("REQ/DLA/")
        assert body["territory_id"] == str(world["a"].id)
        assert body["customer"]["name"] == "Narang Plastics"
        assert body["contact"]["name"] == "Priya"
        assert body["assets"] == [
            {
                "id": str(world["machine"].id),
                "name": "Narang RO - Peenya",
                "serial_number": "RO1K-0042",
                "item_name": "RO Plant 1000 LPH",
            }
        ]
        assert body["address"]["city"] == "Peenya"
        assert (body["status"], body["raised_via"], body["priority"]) == (
            "NEW",
            "WHATSAPP",
            "HIGH",
        )
        assert body["created_by_name"] == "Meena"
        assert body["history"][0]["to"] == "NEW"
        assert body["history"][0]["by_name"] == "Meena"

    def test_a_customer_or_an_asset_is_needed(self, world):
        response = _raise(world, asset_ids=[])
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_a_past_due_open_request_reads_overdue(self, world):
        # A past due date cannot be SET (2026-12-03), but one can pass: made
        # for tomorrow, then the day is moved back in the database.
        body = _raise(world, due_date="2099-01-01").json()
        assert body["is_overdue"] is False
        _tenant_rows(
            lambda: ServiceRequest.all_territories.filter(id=body["id"]).update(
                due_date=datetime.date(2020, 1, 1)
            )
        )
        again = _as(world["desk_a"]).get(f"{world['base']}/{body['id']}/").json()
        assert again["is_overdue"] is True

    def test_needs_dms_request_create(self, world):
        assert _raise(world, user=world["viewer_a"]).status_code == status.HTTP_403_FORBIDDEN


class TestTheList:
    def test_filters_by_status_and_searches(self, world):
        first = _raise(world).json()
        _raise(world, summary="Low pressure", asset_ids=[], customer_id=str(world["narang"].id))
        _move(world, world["desk_a"], first["id"], "COMPLETED")
        client = _as(world["desk_a"])

        working = client.get(f"{world['base']}/", {"status": "COMPLETED"}).json()
        by_serial = client.get(f"{world['base']}/", {"search": "ro1k"}).json()

        assert [row["id"] for row in working] == [first["id"]]
        assert [row["id"] for row in by_serial] == [first["id"]]
        assert len(client.get(f"{world['base']}/").json()) == 2

    def test_somebody_in_dms_alone_is_refused_the_app(self, world):
        refused = _as(world["rep_a"]).get(f"{world['base']}/")
        assert refused.status_code == 403
        assert refused.json()["code"] == "app_not_held"


class TestOneRequest:
    def test_edit_changes_only_what_is_sent(self, world):
        made = _raise(world, description="Since Monday").json()
        body = _as(world["desk_a"]).patch(
            f"{world['base']}/{made['id']}/", {"priority": "CRITICAL"}, format="json"
        ).json()
        assert (body["priority"], body["description"]) == ("CRITICAL", "Since Monday")

    def test_a_cancelled_request_is_read_only(self, world):
        made = _raise(world).json()
        _move(world, world["desk_a"], made["id"], "CANCELLED", "Raised twice")
        response = _as(world["desk_a"]).patch(
            f"{world['base']}/{made['id']}/", {"summary": "x"}, format="json"
        )
        assert response.status_code == status.HTTP_409_CONFLICT
        assert response.json()["code"] == "request_closed"

    def test_only_a_new_request_is_deleted(self, world):
        kept = _raise(world).json()
        gone = _raise(world, summary="Mistake").json()
        _move(world, world["desk_a"], kept["id"], "COMPLETED")
        client = _as(world["desk_a"])

        assert client.delete(f"{world['base']}/{gone['id']}/").status_code == 204
        refused = client.delete(f"{world['base']}/{kept['id']}/")
        assert refused.status_code == 409
        assert refused.json()["code"] == "request_not_new"

    def test_a_viewer_may_read_but_not_change(self, world):
        made = _raise(world).json()
        client = _as(world["viewer_a"])
        url = f"{world['base']}/{made['id']}/"

        assert client.get(url).status_code == 200
        assert client.patch(url, {"summary": "x"}, format="json").status_code == 403
        assert client.delete(url).status_code == 403
        assert _move(world, world["viewer_a"], made["id"], "COMPLETED").status_code == 403


class TestTheStatus:
    def test_moves_along_and_records_who(self, world):
        made = _raise(world).json()
        body = _move(world, world["desk_a"], made["id"], "COMPLETED").json()

        assert body["status"] == "COMPLETED"
        assert body["completed_at"] is not None
        assert [entry["to"] for entry in body["history"]] == ["NEW", "COMPLETED"]

    def test_cancelling_needs_its_own_permission(self, world):
        made = _raise(world).json()

        refused = _move(world, world["helper_a"], made["id"], "CANCELLED", "Not needed")
        assert refused.status_code == status.HTTP_403_FORBIDDEN
        # The same person may move it along.
        moved = _move(world, world["helper_a"], made["id"], "COMPLETED")
        assert moved.status_code == status.HTTP_200_OK

    def test_cancelling_needs_a_reason(self, world):
        made = _raise(world).json()
        response = _move(world, world["desk_a"], made["id"], "CANCELLED")
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_an_impossible_move_is_409(self, world):
        made = _raise(world).json()
        # Nobody starts a request by hand (2026-12-04).
        started = _move(world, world["desk_a"], made["id"], "IN_PROGRESS")
        assert started.status_code == status.HTTP_409_CONFLICT
        assert started.json()["code"] == "starts_with_work_order"
        _move(world, world["desk_a"], made["id"], "COMPLETED")
        response = _move(world, world["desk_a"], made["id"], "CANCELLED", "Too late")
        assert response.status_code == status.HTTP_409_CONFLICT
        assert response.json()["code"] == "invalid_status_move"


class TestWhoSeesIt:
    def test_another_dealerships_request_does_not_exist_for_you(self, world):
        made = _raise(world).json()
        client = _as(world["desk_b"])
        url = f"{world['base']}/{made['id']}/"

        assert client.get(url).status_code == 404
        assert client.patch(url, {"summary": "x"}, format="json").status_code == 404
        assert client.delete(url).status_code == 404
        assert _move(world, world["desk_b"], made["id"], "COMPLETED").status_code == 404
        assert client.get(f"{world['base']}/").json() == []

    def test_a_peers_request_is_hidden_and_the_boss_sees_it(self, world):
        made = _raise(world).json()
        assert _as(world["peer_a"]).get(f"{world['base']}/{made['id']}/").status_code == 404
        assert _as(world["boss_a"]).get(f"{world['base']}/{made['id']}/").status_code == 200


class TestThePickers:
    def test_an_asset_brings_its_customer_and_address(self, world):
        rows = _as(world["desk_a"]).get(
            f"{world['base']}/choices/asset/", {"search": "ro1k"}
        ).json()
        assert rows == [
            {
                "id": str(world["machine"].id),
                "name": "Narang RO - Peenya",
                "serial_number": "RO1K-0042",
                "item_name": "RO Plant 1000 LPH",
                "customer": {"id": str(world["narang"].id), "name": "Narang Plastics"},
                "contact": {"id": str(world["priya"].id), "name": "Priya"},
                "address": {
                    "street1": "Unit 2",
                    "street2": "",
                    "city": "Peenya",
                    "state": "",
                    "zip_code": "",
                    "country": "",
                },
            }
        ]

    def test_an_inactive_asset_is_not_offered(self, world):
        _tenant_rows(
            lambda: services.update_asset(
                asset_id=world["machine"].id, actor_user_id=world["desk_a"].id, status="INACTIVE"
            )
        )
        assert _as(world["desk_a"]).get(f"{world['base']}/choices/asset/").json() == []

    def test_companies_and_contacts_are_offered(self, world):
        client = _as(world["desk_a"])
        companies = client.get(f"{world['base']}/choices/customer/").json()
        contacts = client.get(f"{world['base']}/choices/contact/").json()
        assert [row["name"] for row in companies] == ["Narang Plastics"]
        assert [row["name"] for row in contacts] == ["Priya"]

    def test_another_dealerships_assets_are_not_offered(self, world):
        assert _as(world["desk_b"]).get(f"{world['base']}/choices/asset/").json() == []

    def test_need_dms_request_view(self, world):
        assert _as(world["rep_a"]).get(f"{world['base']}/choices/asset/").status_code == 403
        assert _as(world["desk_a"]).get(f"{world['base']}/choices/x/").status_code == 404
