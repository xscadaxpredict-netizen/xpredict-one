"""
WHAT A VISIT LETS ITS TECHNICIAN SEE (the owner, 2026-12-26; Q166): the work
order and the assets of a visit they go on -- to read, never to change, and with
no prices.

THE WORLD: Meena (dealer A) made the request, its work order and its machine.
Kiru sits at the BRANCH below and goes on the visit, so the work order is filed
above his own place. Handy also goes on one, holding every work order and asset
permission: what stops him is the rule, not his role. Boss is above them all on
the position chart. Everything is asked through the API, where it is decided.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from conftest import TEST_TENANT_ALIAS
from core.organizations.models import Organization, Position, Territory
from core.permissions.models import Permission, Role, RolePermission
from products.sms.api.serializers import _visible_work_orders
from products.sms.site_services import services
from products.sms.site_services.models import Asset, ServiceAppointment, WorkOrder
from products.sms.site_services.tests.test_appointments_api import (  # noqa: F401 -- fixture
    APPOINTMENT_PERMISSIONS,
    _make,
    _move,
    world,
)
from products.sms.site_services.tests.test_assets_api import ASSET_PERMISSIONS
from products.sms.site_services.tests.test_requests_api import (
    REQUEST_PERMISSIONS,
    _as,
    _person,
    _role,
    _tenant_rows,
)
from products.sms.site_services.tests.test_work_orders_api import WORK_ORDER_PERMISSIONS
from shared.base_models import people_scope, territory_scope

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

READS = [
    "sms.dashboard.view",
    "sms.asset.view",
    "sms.request.view",
    "sms.work_order.view",
    "sms.service_appointment.view",
    "sms.service_appointment.start",
    "sms.service_report.view",
    "sms.service_report.create",
]
PRICES = ("base_price", "margin", "gst_rate", "total_amount")


@pytest.fixture
def job(world):  # noqa: F811
    """The machine, the request and its work order, and the people of the docstring."""
    org = Organization.objects.get(slug="requests-api-org")
    dealer_a = Territory.objects.get(organization=org, name="Dealer A")
    branch_a = world["branch_a"]
    engineer = Position.objects.get(organization=org, name="Engineer")
    manager = Position.objects.get(organization=org, name="Service Manager")

    scheduler = Role.objects.get(code="sms.custom_scheduler")
    for code in {*ASSET_PERMISSIONS, *REQUEST_PERMISSIONS, *READS}:
        RolePermission.objects.get_or_create(
            role=scheduler, permission=Permission.objects.get(code=code)
        )
    reads = _role(org, "Field technician", READS)
    handy = _role(
        org,
        "Handy technician",
        {*READS, *WORK_ORDER_PERMISSIONS, *ASSET_PERMISSIONS, *APPOINTMENT_PERMISSIONS},
    )
    people = {
        "kiru": _person(org, branch_a, "kiru@example.com", reads, engineer, "Kiru"),
        "handy": _person(org, dealer_a, "handy@example.com", handy, engineer, "Handy"),
        "peer": _person(org, dealer_a, "peer@example.com", handy, engineer, "Peer"),
        "boss": _person(org, dealer_a, "boss@example.com", reads, manager, "Boss"),
    }
    meena = _as(world["coord_a"])
    sms = world["wo"].removesuffix("/work-orders")

    def machine(name):
        def make():
            return Asset.all_territories.create(
                territory_id=dealer_a.id,
                created_by_user_id=world["coord_a"].id,
                name=name,
                item=_goods(),
                customer_id=world["work_order"].customer_id,
            )

        return _tenant_rows(make)

    ro, other = machine("Peenya RO"), machine("Peenya softener")
    asked = meena.post(
        f"{sms}/requests/",
        {"summary": "RO not producing water", "asset_ids": [str(ro.id)]},
        format="json",
    )
    assert asked.status_code == 201, asked.json()
    converted = meena.post(
        f"{sms}/requests/{asked.json()['id']}/convert/",
        {
            "summary": "Fix the RO",
            "asset_ids": [str(ro.id)],
            "items": [
                {"product_id": _product("Membrane cleaning"), "quantity": 1},
                {"product_id": _product("Filter cartridge"), "quantity": 2},
            ],
        },
        format="json",
    )
    assert converted.status_code == 201, converted.json()
    order = converted.json()
    service = next(line["id"] for line in order["items"] if line["line_type"] == "SERVICE")
    return {
        **world,
        **people,
        "dealer_a": dealer_a,
        "sms": sms,
        "ro": ro,
        "other": other,
        "order": order,
        "service": service,
    }


def _goods():
    from products.shared.models import ItemType, ProductCatalog

    return ProductCatalog.all_territories.filter(item_type=ItemType.GOODS).first()


def _product(name) -> str:
    from products.shared.models import ProductCatalog

    return str(_tenant_rows(lambda: ProductCatalog.all_territories.get(name=name)).id)


def _visit(job, who) -> dict:
    """A visit for the RO's work order that `who` goes on."""
    made = _make(
        job,
        work_order_id=job["order"]["id"],
        technician_user_id=str(job[who].id) if who else None,
        line_ids=[job["service"]],
    )
    assert made.status_code == 201, made.json()
    return made.json()


def _get(job, who, path):
    return _as(job[who]).get(f"{job['sms']}/{path}")


def _order(job, who):
    return _get(job, who, f"work-orders/{job['order']['id']}/")


class TestTheWorkOrder:
    def test_a_branch_technician_sees_it_whole_but_for_the_prices(self, job):
        assert _order(job, "kiru").status_code == 404  # before there is a visit
        _visit(job, "kiru")

        response = _order(job, "kiru")

        assert response.status_code == 200
        body = response.json()
        assert body["only_by_visit"] is True
        assert (body["wo_no"], body["summary"]) == (job["order"]["wo_no"], "Fix the RO")
        # Filed above Kiru's branch, its lines and machine still come with it.
        assert [asset["name"] for asset in body["assets"]] == ["Peenya RO"]
        assert [(x["item_name"], x["quantity"], x["line_type"]) for x in body["items"]] == [
            ("Membrane cleaning", 1, "SERVICE"),
            ("Filter cartridge", 2, "PART"),
        ]

    def test_no_price_is_sent_anywhere_in_it(self, job):
        _visit(job, "kiru")
        body = _order(job, "kiru").json()
        assert body["amount"] is None
        for line in body["items"]:
            assert [line[price] for price in PRICES] == [None] * 4
        # Not under another name either: none of the amounts is in the answer.
        dearest = [job["order"]["amount"], *(x["total_amount"] for x in job["order"]["items"])]
        sent = _numbers(body)
        assert all(amount and amount not in sent for amount in dearest)

    def test_whoever_made_it_still_sees_the_prices(self, job):
        _visit(job, "kiru")
        body = _order(job, "coord_a").json()
        assert body["only_by_visit"] is False
        assert body["amount"] == job["order"]["amount"] > 0
        assert [x["base_price"] for x in body["items"]] == [2000.0, 450.0]

    def test_its_owner_sees_the_prices_even_when_they_go_on_the_visit(self, job):
        _visit(job, "handy")
        _tenant_rows(
            lambda: WorkOrder.all_territories.filter(id=job["order"]["id"]).update(
                owner_user_id=job["handy"].id
            )
        )
        body = _order(job, "handy").json()
        assert body["only_by_visit"] is False
        assert body["amount"] == job["order"]["amount"]

    def test_the_list_has_it_and_no_other(self, job):
        _visit(job, "kiru")
        rows = _get(job, "kiru", "work-orders/").json()
        # `world`'s own work order, which no visit is for, is not there.
        assert [row["id"] for row in rows] == [job["order"]["id"]]
        assert rows[0]["amount"] is None


class TestTheMachine:
    def test_the_technician_sees_the_visits_machine_alone(self, job):
        assert _get(job, "kiru", f"assets/{job['ro'].id}/").status_code == 404
        _visit(job, "kiru")

        machine = _get(job, "kiru", f"assets/{job['ro'].id}/")

        assert machine.status_code == 200
        assert (machine.json()["name"], machine.json()["only_by_visit"]) == ("Peenya RO", True)
        assert [row["name"] for row in _get(job, "kiru", "assets/").json()] == ["Peenya RO"]
        # The same customer's other machine is no part of the job.
        assert _get(job, "kiru", f"assets/{job['other'].id}/").status_code == 404

    def test_whoever_recorded_it_may_still_change_it(self, job):
        _visit(job, "kiru")
        rows = _get(job, "coord_a", "assets/").json()
        assert {row["name"]: row["only_by_visit"] for row in rows} == {
            "Peenya RO": False,
            "Peenya softener": False,
        }
        renamed = _as(job["coord_a"]).patch(
            f"{job['sms']}/assets/{job['ro'].id}/", {"notes": "New pump"}, format="json"
        )
        assert renamed.status_code == 200


class TestNeverToChange:
    """Handy's role lets him edit, move, delete and schedule: the rule refuses each."""

    @pytest.fixture(autouse=True)
    def _he_goes(self, job):
        _visit(job, "handy")
        assert _order(job, "handy").json()["only_by_visit"] is True

    def _refused(self, response):
        assert response.status_code == 403, response.content
        assert response.json()["code"] == "seen_only_by_visit"

    def test_the_work_order(self, job):
        handy, url = _as(job["handy"]), f"{job['sms']}/work-orders/{job['order']['id']}/"
        self._refused(handy.patch(url, {"summary": "Mine now"}, format="json"))
        self._refused(handy.delete(url))
        for to in ("IN_PROGRESS", "CANCELLED"):
            self._refused(handy.post(f"{url}status/", {"status": to, "reason": "x"}, format="json"))

        kept = _order(job, "coord_a").json()
        assert (kept["summary"], kept["status"]) == ("Fix the RO", "NEW")

    def test_no_second_visit_for_it(self, job):
        self._refused(_make(job, user=job["handy"], work_order_id=job["order"]["id"], line_ids=[]))
        offered = _get(job, "handy", "appointments/choices/work_order/").json()
        assert offered == []

    def test_the_machine(self, job):
        handy, url = _as(job["handy"]), f"{job['sms']}/assets/{job['ro'].id}/"
        self._refused(handy.patch(url, {"name": "Mine"}, format="json"))
        self._refused(handy.delete(url))
        assert _get(job, "coord_a", f"assets/{job['ro'].id}/").json()["name"] == "Peenya RO"


class TestWhoElse:
    def test_somebody_above_the_technician_sees_what_they_do(self, job):
        # Boss is above Meena as well, so take the work order out of her hands.
        def nobodys():
            WorkOrder.all_territories.filter(id=job["order"]["id"]).update(
                created_by_user_id=None, owner_user_id=None
            )

        _visit(job, "handy")
        _tenant_rows(nobodys)
        body = _order(job, "boss").json()
        assert (body["only_by_visit"], body["amount"]) == (True, None)

    def test_a_colleague_beside_them_does_not(self, job):
        _visit(job, "handy")
        assert _order(job, "peer").status_code == 404
        assert _get(job, "peer", f"assets/{job['ro'].id}/").status_code == 404
        assert _get(job, "peer", "work-orders/").json() == []

    def test_owning_the_visit_is_not_going_on_it(self, job):
        visit = _visit(job, "handy")
        _tenant_rows(
            lambda: ServiceAppointment.all_territories.filter(id=visit["id"]).update(
                owner_user_id=job["peer"].id
            )
        )
        seen = _get(job, "peer", f"appointments/{visit['id']}/")
        assert seen.status_code == 200
        assert seen.json()["work_order"]["in_sight"] is False
        assert _order(job, "peer").status_code == 404

    def test_another_dealership_does_not(self, job):
        _visit(job, "kiru")
        assert _order(job, "coord_b").status_code == 404

    def test_the_role_still_decides_whether_they_open_the_page(self, job):
        _visit(job, "tech_branch")  # this role sees visits, not work orders
        assert _order(job, "tech_branch").status_code == 403
        assert _get(job, "tech_branch", f"assets/{job['ro'].id}/").status_code == 403


class TestWhileTheVisitIsTheirs:
    def test_a_cancelled_visit_shows_it_no_longer(self, job):
        visit = _visit(job, "kiru")
        assert _order(job, "kiru").status_code == 200
        assert _move(job, job["coord_a"], visit["id"], "CANCELLED", "Rain").status_code == 200
        assert _order(job, "kiru").status_code == 404
        assert _get(job, "kiru", f"assets/{job['ro'].id}/").status_code == 404

    def test_a_visit_given_to_somebody_else_moves_with_it(self, job):
        visit = _visit(job, "kiru")
        moved = _as(job["coord_a"]).patch(
            f"{job['sa']}/{visit['id']}/",
            {"technician_user_id": str(job["handy"].id)},
            format="json",
        )
        assert moved.status_code == 200, moved.json()
        assert _order(job, "kiru").status_code == 404
        assert _order(job, "handy").status_code == 200

    def test_a_visit_nobody_goes_on_shows_it_to_nobody(self, job):
        _visit(job, None)
        for who in ("kiru", "handy", "peer"):
            assert _order(job, who).status_code == 404

    def test_a_finished_visit_still_shows_it(self, job):
        visit = _visit(job, "kiru")
        _tenant_rows(
            lambda: ServiceAppointment.all_territories.filter(id=visit["id"]).update(
                status="COMPLETED"
            )
        )
        assert _order(job, "kiru").status_code == 200


class TestWhatIsLinked:
    """A record names what it hangs off, and says whether the reader may open it."""

    def test_the_visit_and_its_report_say_whether_the_work_order_opens(self, job):
        visit = _visit(job, "kiru")
        url = f"appointments/{visit['id']}/"
        assert _get(job, "kiru", url).json()["work_order"]["in_sight"] is True
        assert _get(job, "coord_a", url).json()["work_order"]["in_sight"] is True

        assert _move(job, job["kiru"], visit["id"], "IN_PROGRESS").status_code == 200
        written = _as(job["kiru"]).post(
            f"{job['sms']}/appointment-reports/", {"appointment_id": visit["id"]}, format="json"
        )
        assert written.status_code == 201, written.json()
        assert written.json()["work_order"]["in_sight"] is True

        _move(job, job["coord_a"], visit["id"], "CANCELLED", "Rain")
        assert _get(job, "kiru", url).json()["work_order"]["in_sight"] is False
        report = _get(job, "kiru", f"appointment-reports/{written.json()['id']}/").json()
        assert report["work_order"]["in_sight"] is False

    def test_the_work_order_says_whether_its_request_opens(self, job):
        _visit(job, "kiru")
        asked = job["order"]["request"]
        assert _order(job, "coord_a").json()["request"] == {**asked, "in_sight": True}
        assert _order(job, "kiru").json()["request"] == {**asked, "in_sight": False}
        assert _get(job, "kiru", f"requests/{asked['id']}/").status_code == 404


class TestWhereItIsNamed:
    """A message or a schedule names a work order only to somebody who sees it."""

    @pytest.mark.parametrize(("who", "named"), [("kiru", True), ("peer", False)])
    def test_by_its_number(self, job, who, named):
        _visit(job, "kiru")
        place = job["branch_a"] if who == "kiru" else job["dealer_a"]

        def asked():
            order = WorkOrder.all_territories.get(id=job["order"]["id"])
            with territory_scope({place.id}), people_scope(frozenset({job[who].id})):
                a_schedules = SimpleNamespace(root=SimpleNamespace())
                return (
                    services._work_order_named(order),
                    _visible_work_orders(a_schedules, [order.id]),
                )

        message, listed = _tenant_rows(asked)
        number, order_id = job["order"]["wo_no"], job["order"]["id"]
        assert message == (f"work order {number}" if named else "another work order")
        assert listed == ({order_id} if named else set())


class TestTheDashboard:
    def test_a_tile_counts_what_its_list_shows(self, job):
        before = _get(job, "kiru", "dashboard/").json()
        assert (before["work_orders"]["open"], before["assets"]["active"]) == (0, 0)
        _visit(job, "kiru")
        after = _get(job, "kiru", "dashboard/").json()
        assert after["work_orders"]["open"] == len(_get(job, "kiru", "work-orders/").json()) == 1
        assert after["assets"]["active"] == len(_get(job, "kiru", "assets/").json()) == 1


class TestPickersCarryNoPrices:
    def test_a_report_lines_items_come_without_them(self, job):
        items = _get(job, "kiru", "appointment-reports/choices/item/?search=clean").json()
        assert [set(row) for row in items] == [{"id", "name", "item_code", "item_type", "unit"}]
        assert (items[0]["name"], items[0]["item_type"]) == ("Membrane cleaning", "SERVICE")

    def test_the_work_order_forms_do_so_only_whoever_fills_it_in_is_sent_them(self, job):
        assert _get(job, "kiru", "work-orders/choices/item/").status_code == 403
        # The pickers with no price in them stay open to anybody who sees work orders.
        assert _get(job, "kiru", "work-orders/choices/customer/").status_code == 200
        for one in ("sms.work_order.create", "sms.work_order.update"):
            role = Role.objects.get(name="Field technician")
            RolePermission.objects.filter(
                role=role, permission__code__in=WORK_ORDER_PERMISSIONS[1:]
            ).delete()
            RolePermission.objects.create(role=role, permission=Permission.objects.get(code=one))
            assert _get(job, "kiru", "work-orders/choices/item/").status_code == 200


def _numbers(value) -> set[float]:
    """Every number anywhere in an answer, whatever it is called."""
    found: set[float] = set()
    json.loads(
        json.dumps(value),
        parse_float=lambda text: found.add(float(text)),
        parse_int=lambda text: found.add(float(text)),
    )
    return found
