"""
Services -> Scheduled Maintenance, step C (the owner, 2026-12-07): the endpoints
and their permissions.

`site-services/maintenance-schedules/` lists and makes one,
`maintenance-schedules/<id>/` reads, edits and deletes, `.../<id>/status/`
cancels or takes back, `maintenance-schedules/choices/<customer|plan|asset|item>/`
feeds the form in its order (customer, then a live plan, then one of its
assets). `dms.maintenance_schedule.*` are held by NO built-in role -- the owner
alone at first -- so these tests give them through an organisation's own roles.

Pinned: each method's permission (403) -- cancelling is `...cancel`, taking
back `...update`; another dealer gets 404, and so does somebody who may not see
the PLAN (a schedule is seen like its plan); the services' refusals as 422 /
409; the record's shape, its VISITS worked out on every read (a work order made
for a date is named only for somebody who may see it); the filters; the pickers.
"""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest
from rest_framework import status

from conftest import TEST_TENANT_ALIAS, add_dealer
from core.organizations.services import add_position
from core.permissions.models import AppCode, Role
from products.dms.sales.models import Customer, ItemType, ProductCatalog, quote_today
from products.dms.site_services import services
from products.dms.site_services.models import WorkOrder
from products.dms.site_services.tests.test_amc_plans import amc_type
from products.dms.site_services.tests.test_requests_api import (
    _as,
    _org,
    _person,
    _role,
    _tenant_rows,
)

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

SM_PERMISSIONS = [
    "dms.maintenance_schedule.view",
    "dms.maintenance_schedule.create",
    "dms.maintenance_schedule.update",
    "dms.maintenance_schedule.delete",
    "dms.maintenance_schedule.cancel",
]
TODAY = quote_today()
DAY = datetime.timedelta(days=1)
START = TODAY - 30 * DAY  # a plan that is live today


def _iso(day: datetime.date) -> str:
    return day.isoformat()


@pytest.fixture
def world():
    org = _org()
    dealer_a = add_dealer(organization=org, name="Dealer A", code="DLA")
    dealer_b = add_dealer(organization=org, name="Dealer B", code="DLB")
    manager = add_position(organization=org, name="Service Manager")
    engineer = add_position(organization=org, name="Engineer", reports_to_id=manager.pk)
    planner = _role(org, "Maintenance planner", [*SM_PERMISSIONS, "dms.amc_plan.view"])
    keeper = _role(
        org,
        "Maintenance keeper",
        ["dms.maintenance_schedule.view", "dms.maintenance_schedule.update"],
    )
    viewer = _role(org, "Maintenance viewer", ["dms.maintenance_schedule.view"])

    people = {
        "planner_a": _person(org, dealer_a, "plan.a@example.com", planner, engineer, "Meena"),
        "boss_a": _person(org, dealer_a, "boss.a@example.com", planner, manager),
        "keeper_a": _person(org, dealer_a, "keep.a@example.com", keeper, manager),
        "viewer_a": _person(org, dealer_a, "view.a@example.com", viewer, manager),
        "planner_b": _person(org, dealer_b, "plan.b@example.com", planner, engineer),
    }

    def rows():
        ro = ProductCatalog.all_territories.create(
            shared=True, name="RO Plant", item_type=ItemType.GOODS
        )
        cleaning = ProductCatalog.all_territories.create(
            shared=True,
            name="Membrane cleaning",
            item_type=ItemType.SERVICE,
            is_sellable=True,
            base_price=Decimal("2000"),
        )
        mine = people["planner_a"].id
        narang = Customer.all_territories.create(
            territory_id=dealer_a.id, created_by_user_id=mine, name="Narang Plastics"
        )
        walk_in = Customer.all_territories.create(
            territory_id=dealer_a.id, created_by_user_id=mine, name="Walk-in Ravi"
        )

        def machine(name, customer):
            return services.create_asset(
                territory_id=dealer_a.id, actor_user_id=mine, item_id=ro.id,
                customer_id=customer.id, name=name,
            )

        peenya, hosur, ravis = (
            machine("Narang RO - Peenya", narang),
            machine("Narang RO - Hosur", narang),
            machine("Ravi's RO", walk_in),
        )

        def plan(customer, assets, *, by=mine, start=START):
            return services.create_amc_plan(
                territory_id=dealer_a.id, actor_user_id=by, customer_id=customer.id,
                asset_ids=[a.id for a in assets], start_date=start, tenure_months=12,
                plan_type_id=amc_type().id,
            )

        return {
            "cleaning": cleaning,
            "narang": narang,
            "walk_in": walk_in,
            "peenya": peenya,
            "hosur": hosur,
            "ravis": ravis,
            "plan": plan(narang, [peenya, hosur]),
            # The boss's plan: the planner (below the boss) may not see it.
            "boss_plan": plan(walk_in, [ravis], by=people["boss_a"].id),
            "dealer_a": dealer_a,
        }

    base = f"/api/v1/orgs/{org.slug}/dms/site-services"
    return {**people, **_tenant_rows(rows), "sm": f"{base}/maintenance-schedules"}


def _make(world, user=None, **body):
    data = {
        "plan_id": str(world["plan"].id),
        "asset_id": str(world["peenya"].id),
        "frequency": "QUARTERLY",
        "summary": "Quarterly service",
        "start_time": "10:00",
        "end_time": "13:00",
        "appointment_notes": "Carry a spare filter",
        "items": [{"product_id": str(world["cleaning"].id), "quantity": 2, "margin": 10}],
    }
    data.update(body)
    return _as(user or world["planner_a"]).post(f"{world['sm']}/", data, format="json")


def _status(world, user, schedule_id, to, reason=""):
    return _as(user).post(
        f"{world['sm']}/{schedule_id}/status/", {"status": to, "reason": reason}, format="json"
    )


def _work_order_for(world, schedule_id, day, by):
    """A work order made for one of the schedule's dates (step E will do this)."""

    def make():
        work_order = services.create_work_order(
            territory_id=world["dealer_a"].id,
            actor_user_id=by.id,
            customer_id=world["narang"].id,
            summary="Quarterly service",
        )
        WorkOrder.all_territories.filter(id=work_order.id).update(
            schedule_id=schedule_id, scheduled_for=day
        )
        return work_order

    return _tenant_rows(make)


class TestMakingOne:
    def test_the_record(self, world):
        response = _make(world)

        assert response.status_code == status.HTTP_201_CREATED, response.json()
        body = response.json()
        assert body["sm_no"].startswith("SM/DLA/")
        assert body["plan"]["amc_no"] == world["plan"].amc_no
        assert body["plan"]["state"] == "ACTIVE"
        assert body["customer"]["name"] == "Narang Plastics"
        assert body["asset"]["name"] == "Narang RO - Peenya"
        assert (body["frequency"], body["first_visit_date"]) == ("QUARTERLY", _iso(START))
        assert (body["start_time"], body["end_time"]) == ("10:00", "13:00")
        assert "technician" not in body and "technician_user_id" not in body
        # THE WORK ORDER'S OWN LINE SHAPE (the owner, 2026-12-07): the base price is
        # the catalogue's today, the total worked out with margin and tax.
        [line] = body["items"]
        assert (line["item_name"], line["line_type"], line["quantity"]) == (
            "Membrane cleaning",
            "SERVICE",
            2,
        )
        assert (line["base_price"], line["margin"], line["gst_rate"]) == (2000.0, 10.0, 18.0)
        assert line["total_amount"] == 5192.0  # 2 x 2000 x 1.10 x 1.18
        assert body["amount"] == 5192.0
        assert (body["status"], body["makes_visits"]) == ("ACTIVE", True)
        assert [v["date"] for v in body["visits"]] == [
            _iso(services.add_months(START, 3 * n)) for n in range(4)
        ]
        assert not any(v["made"] for v in body["visits"])
        assert body["next_visit"] == _iso(services.add_months(START, 3))
        assert [h["to"] for h in body["history"]] == ["ACTIVE"]
        assert body["created_by_name"] == "Meena"

    def test_the_services_refusals_reach_the_client(self, world):
        assert _make(world, asset_id=str(world["ravis"].id)).status_code == 422
        assert _make(world, summary="").status_code == 422
        assert _make(world, frequency="FORTNIGHTLY").status_code == 422
        assert _make(world, first_visit_date=_iso(START - DAY)).status_code == 422
        assert _make(world, start_time="13:00", end_time="10:00").status_code == 422

        services_cancel = _tenant_rows(
            lambda: services.cancel_amc_plan(
                plan_id=world["plan"].id, actor_user_id=world["planner_a"].id, reason="Left"
            )
        )
        assert services_cancel.status == "CANCELLED"
        refused = _make(world)
        assert refused.status_code == status.HTTP_409_CONFLICT
        assert refused.json()["code"] == "amc_plan_cancelled"


class TestEditing:
    def test_a_new_interval_works_the_visits_out_again_and_the_plan_is_fixed(self, world):
        made = _make(world).json()
        url = f"{world['sm']}/{made['id']}/"

        body = _as(world["planner_a"]).patch(url, {"frequency": "MONTHLY"}, format="json")
        assert body.status_code == 200, body.json()
        assert len(body.json()["visits"]) == 12

        locked = _as(world["planner_a"]).patch(
            url, {"asset_id": str(world["hosur"].id)}, format="json"
        )
        assert locked.status_code == status.HTTP_409_CONFLICT
        assert locked.json()["code"] == "asset_locked"

    def test_cancel_then_take_back(self, world):
        made = _make(world).json()
        assert _status(world, world["planner_a"], made["id"], "CANCELLED").status_code == 422
        cancelled = _status(world, world["planner_a"], made["id"], "CANCELLED", "Asset moved")
        assert (cancelled.json()["status"], cancelled.json()["makes_visits"]) == (
            "CANCELLED",
            False,
        )
        assert cancelled.json()["next_visit"] is None
        back = _status(world, world["planner_a"], made["id"], "ACTIVE")
        assert back.json()["status"] == "ACTIVE"

    def test_deleted_until_it_has_made_a_work_order(self, world):
        made = _make(world).json()
        _work_order_for(world, made["id"], START, world["planner_a"])
        refused = _as(world["planner_a"]).delete(f"{world['sm']}/{made['id']}/")
        assert refused.status_code == status.HTTP_409_CONFLICT
        assert refused.json()["code"] == "schedule_has_work_orders"


class TestPermissions:
    def test_making_editing_deleting_need_their_own(self, world):
        assert _make(world, user=world["viewer_a"]).status_code == status.HTTP_403_FORBIDDEN
        made = _make(world).json()
        url = f"{world['sm']}/{made['id']}/"
        viewer = _as(world["viewer_a"])
        assert viewer.get(url).status_code == 200
        assert viewer.patch(url, {"summary": "x"}, format="json").status_code == 403
        assert viewer.delete(url).status_code == 403
        assert _as(world["planner_a"]).delete(url).status_code == status.HTTP_204_NO_CONTENT

    def test_cancelling_needs_cancel_taking_back_needs_update(self, world):
        made = _make(world).json()
        keeper = world["keeper_a"]  # view + update, no cancel
        assert _status(world, keeper, made["id"], "CANCELLED", "No").status_code == 403
        assert _status(world, world["planner_a"], made["id"], "CANCELLED", "No").status_code == 200
        assert _status(world, world["viewer_a"], made["id"], "ACTIVE").status_code == 403
        assert _status(world, keeper, made["id"], "ACTIVE").status_code == 200

    def test_no_built_in_role_holds_them(self, world):
        for role in Role.objects.filter(
            app_id=AppCode.DMS, organization_id__isnull=True
        ).exclude(code__in=["dms.owner", "dms.admin"]):
            # DMS Owner / DMS Admin hold every DMS permission (2026-12-17).
            held = set(role.permissions.values_list("code", flat=True))
            assert not held & set(SM_PERMISSIONS), role.code


class TestWhoSeesIt:
    def test_another_dealers_schedule_does_not_exist_for_you(self, world):
        made = _make(world).json()
        other = _as(world["planner_b"])
        url = f"{world['sm']}/{made['id']}/"
        assert other.get(url).status_code == 404
        assert other.patch(url, {"summary": "x"}, format="json").status_code == 404
        assert other.delete(url).status_code == 404
        assert _status(world, world["planner_b"], made["id"], "CANCELLED", "x").status_code == 404
        assert other.get(f"{world['sm']}/").json() == []

    def test_seen_like_its_plan(self, world):
        # The boss schedules under the boss's plan: the planner below sees neither.
        made = _make(
            world,
            user=world["boss_a"],
            plan_id=str(world["boss_plan"].id),
            asset_id=str(world["ravis"].id),
        ).json()
        planner = _as(world["planner_a"])
        assert planner.get(f"{world['sm']}/{made['id']}/").status_code == 404
        assert planner.get(f"{world['sm']}/").json() == []
        # Nor may the planner make one under it.
        assert (
            _make(world, plan_id=str(world["boss_plan"].id), asset_id=str(world["ravis"].id))
            .status_code == 404
        )
        assert len(_as(world["boss_a"]).get(f"{world['sm']}/").json()) == 1


class TestVisits:
    def test_a_made_date_names_its_work_order_for_who_may_see_it(self, world):
        made = _make(world).json()
        # The boss makes the first visit's work order: the planner (below) may
        # not see it, but still sees that the date is made.
        work_order = _work_order_for(world, made["id"], START, world["boss_a"])

        mine = _as(world["planner_a"]).get(f"{world['sm']}/{made['id']}/").json()
        assert mine["visits"][0] == {
            "date": _iso(START), "made": True, "missed": False, "skipped": None,
            "work_order": None,
        }
        assert mine["visits"][1]["made"] is False

        boss = _as(world["boss_a"]).get(f"{world['sm']}/{made['id']}/").json()
        assert boss["visits"][0]["work_order"] == {
            "id": str(work_order.id),
            "wo_no": work_order.wo_no,
            "status": "NEW",
        }


class TestFilters:
    def test_by_plan_asset_customer_status_and_search(self, world):
        first = _make(world).json()
        second = _make(world, asset_id=str(world["hosur"].id), summary="Yearly overhaul").json()
        _status(world, world["planner_a"], second["id"], "CANCELLED", "Moved")
        boss = _as(world["boss_a"])

        def numbers(**params):
            return {row["sm_no"] for row in boss.get(f"{world['sm']}/", params).json()}

        assert numbers() == {first["sm_no"], second["sm_no"]}
        assert numbers(asset_id=str(world["peenya"].id)) == {first["sm_no"]}
        assert numbers(plan_id=str(world["plan"].id)) == {first["sm_no"], second["sm_no"]}
        assert numbers(customer_id=str(world["walk_in"].id)) == set()
        assert numbers(status="CANCELLED") == {second["sm_no"]}
        assert numbers(search="overhaul") == {second["sm_no"]}
        assert numbers(search="Peenya") == {first["sm_no"]}


class TestPickers:
    def _choices(self, world, kind, user=None, **params):
        return _as(user or world["planner_a"]).get(f"{world['sm']}/choices/{kind}/", params)

    def test_customer_then_live_plan_then_its_assets(self, world):
        customers = {row["name"] for row in self._choices(world, "customer").json()}
        assert {"Narang Plastics", "Walk-in Ravi"} <= customers

        plans = self._choices(world, "plan", customer_id=str(world["narang"].id)).json()
        assert [row["amc_no"] for row in plans] == [world["plan"].amc_no]
        # The boss's plan is not the planner's to see.
        assert self._choices(world, "plan", customer_id=str(world["walk_in"].id)).json() == []

        assets = self._choices(world, "asset", plan_id=str(world["plan"].id)).json()
        assert {row["name"] for row in assets} == {"Narang RO - Peenya", "Narang RO - Hosur"}
        assert self._choices(world, "asset").json() == []
        assert self._choices(world, "asset", plan_id=str(world["boss_plan"].id)).json() == []

        items = {row["name"] for row in self._choices(world, "item").json()}
        assert "Membrane cleaning" in items
        assert self._choices(world, "nonsense").status_code == 404

    def test_a_cancelled_plan_is_not_offered(self, world):
        _tenant_rows(
            lambda: services.cancel_amc_plan(
                plan_id=world["plan"].id, actor_user_id=world["planner_a"].id, reason="Left"
            )
        )
        assert self._choices(world, "plan", customer_id=str(world["narang"].id)).json() == []


class TestTheResponsiblePerson:
    """
    THE OWNER (the owner, 2026-12-08): the daily run makes each
    visit's work order in their name. The creator unless another is named;
    somebody who can see the schedule's territory (placed there or above).
    """

    def test_the_creator_by_default_another_by_name_never_a_sibling(self, world):
        made = _make(world)
        assert made.status_code == status.HTTP_201_CREATED, made.json()
        body = made.json()
        assert body["owner"] == {"id": str(world["planner_a"].id), "name": "Meena"}

        url = f"{world['sm']}/{body['id']}/"
        boss = str(world["boss_a"].id)
        edited = _as(world["planner_a"]).patch(url, {"owner_user_id": boss}, format="json")
        assert edited.status_code == 200, edited.json()
        assert edited.json()["owner"]["id"] == boss

        # Dealer B's planner cannot see Dealer A's work orders.
        refused = _as(world["planner_a"]).patch(
            url, {"owner_user_id": str(world["planner_b"].id)}, format="json"
        )
        assert refused.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_the_picker_offers_who_can_see_the_plans_territory(self, world):
        offered = _as(world["planner_a"]).get(
            f"{world['sm']}/choices/owner/", {"plan_id": str(world["plan"].id)}
        ).json()
        ids = {row["user_id"] for row in offered}
        assert str(world["planner_a"].id) in ids and str(world["boss_a"].id) in ids
        assert str(world["planner_b"].id) not in ids
        # No plan, a plan they cannot see, or nonsense: nobody.
        for params in ({}, {"plan_id": str(world["boss_plan"].id)}, {"plan_id": "x"}):
            got = _as(world["planner_a"]).get(f"{world['sm']}/choices/owner/", params)
            assert got.status_code == 200 and got.json() == []


class TestMissedVisits:
    def test_a_passed_date_with_no_work_order_is_missed(self, world):
        body = _make(world, first_visit_date=_iso(START), frequency="MONTHLY").json()
        visits = {v["date"]: v for v in body["visits"]}
        assert visits[_iso(START)]["missed"] is True
        upcoming = [v for v in body["visits"] if v["date"] >= _iso(TODAY)]
        assert upcoming and not any(v["missed"] for v in upcoming)


class TestMissedVisitActions:
    """
    `maintenance-schedules/<id>/visits/` (the owner, 2026-12-08): make a missed
    visit now, skip it, undo the skip -- `view` and `update`, like every change.
    """

    def _act(self, world, user, schedule_id, **body):
        return _as(user).post(f"{world['sm']}/{schedule_id}/visits/", body, format="json")

    def test_make_skip_and_undo_through_the_endpoint(self, world):
        schedule = _make(world, first_visit_date=_iso(START), frequency="MONTHLY").json()
        first = schedule["visits"][0]
        assert (first["missed"], first["skipped"]) == (True, None)

        skipped = self._act(
            world, world["planner_a"], schedule["id"],
            date=first["date"], action="skip", reason="Customer away",
        )
        assert skipped.status_code == 200, skipped.json()
        row = skipped.json()["visits"][0]
        assert row["missed"] is False
        assert (row["skipped"]["reason"], row["skipped"]["by_name"]) == ("Customer away", "Meena")

        undone = self._act(
            world, world["planner_a"], schedule["id"], date=first["date"], action="undo_skip"
        )
        assert undone.json()["visits"][0]["missed"] is True

        late = self._act(
            world, world["planner_a"], schedule["id"],
            date=first["date"], action="make", on_date=_iso(TODAY),
        )
        assert late.status_code == 200, late.json()
        row = late.json()["visits"][0]
        assert row["made"] is True and row["work_order"]["wo_no"].startswith("WO/")

    def test_needs_update_and_another_dealer_gets_404(self, world):
        schedule = _make(world, first_visit_date=_iso(START), frequency="MONTHLY").json()
        body = {"date": schedule["visits"][0]["date"], "action": "skip", "reason": "x"}
        assert self._act(world, world["viewer_a"], schedule["id"], **body).status_code == 403
        assert self._act(world, world["planner_b"], schedule["id"], **body).status_code == 404
        bad = self._act(world, world["planner_a"], schedule["id"], date=body["date"], action="x")
        assert bad.status_code == 422
        # Nothing changed.
        again = _as(world["planner_a"]).get(f"{world['sm']}/{schedule['id']}/").json()
        assert again["visits"][0]["missed"] is True
