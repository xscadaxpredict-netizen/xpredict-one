"""
Services -> AMC Plans, step 2 (the owner, 2026-12-04): the endpoints and their
permissions, and AN ASSET SAYING ITS AMC.

`site-services/amc-plans/` lists and makes one, `amc-plans/<id>/` reads, edits
and deletes, `amc-plans/<id>/status/` cancels or takes back,
`amc-plans/choices/<customer|asset>/` feeds the form. `dms.amc_plan.*` are
held by NO built-in role -- the owner alone at first -- so these tests give
them through an organisation's own roles. The plan is THE CONTRACT ONLY (the
split, 2026-12-07): no interval, visits or services per visit.

Pinned: each method's permission (403) -- cancelling is `dms.amc_plan.cancel`,
taking back `...update`; another dealer gets 404; the services' refusals as
422 / 409; the record's shape (state, tenure, period); the asset record's
`amc` (its plan named only for somebody who may see the plan); the pickers.
"""

from __future__ import annotations

import datetime

import pytest
from rest_framework import status

from conftest import TEST_TENANT_ALIAS, add_dealer
from core.organizations.services import add_position
from core.permissions.models import AppCode, Role
from products.dms.sales.models import Customer, ItemType, ProductCatalog, quote_today
from products.dms.site_services import services
from products.dms.site_services.tests.test_amc_plans import amc_type
from products.dms.site_services.tests.test_requests_api import (
    _as,
    _org,
    _person,
    _role,
    _tenant_rows,
)

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

AMC_PERMISSIONS = [
    "dms.amc_plan.view",
    "dms.amc_plan.create",
    "dms.amc_plan.update",
    "dms.amc_plan.delete",
    "dms.amc_plan.cancel",
]
TODAY = quote_today()


def _iso(day: datetime.date) -> str:
    return day.isoformat()


@pytest.fixture
def world():
    org = _org()
    dealer_a = add_dealer(organization=org, name="Dealer A", code="DLA")
    dealer_b = add_dealer(organization=org, name="Dealer B", code="DLB")
    manager = add_position(organization=org, name="Service Manager")
    engineer = add_position(organization=org, name="Engineer", reports_to_id=manager.pk)
    planner = _role(org, "AMC planner", [*AMC_PERMISSIONS, "dms.asset.view"])
    keeper = _role(org, "AMC keeper", ["dms.amc_plan.view", "dms.amc_plan.update"])
    viewer = _role(org, "AMC viewer", ["dms.amc_plan.view"])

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
        mine = people["planner_a"].id
        narang = Customer.all_territories.create(
            territory_id=dealer_a.id, created_by_user_id=mine, name="Narang Plastics"
        )
        walk_in = Customer.all_territories.create(
            territory_id=dealer_a.id, created_by_user_id=mine, name="Walk-in Ravi"
        )

        def machine(name, customer):
            # The planner's machines: they see them, and so does everybody above.
            return services.create_asset(
                territory_id=dealer_a.id,
                actor_user_id=people["planner_a"].id,
                item_id=ro.id,
                customer_id=customer.id,
                name=name,
            )

        return {
            "narang": narang,
            "walk_in": walk_in,
            "peenya": machine("Narang RO - Peenya", narang),
            "hosur": machine("Narang RO - Hosur", narang),
            "ravis": machine("Ravi's RO", walk_in),
            "comprehensive": amc_type("Comprehensive"),
            "labour_only": amc_type("Non-Comprehensive"),
        }

    base = f"/api/v1/orgs/{org.slug}/dms/site-services"
    return {
        **people,
        **_tenant_rows(rows),
        "amc": f"{base}/amc-plans",
        "assets": f"{base}/assets",
    }


def _make(world, user=None, **body):
    data = {
        "customer_id": str(world["narang"].id),
        "asset_ids": [str(world["peenya"].id), str(world["hosur"].id)],
        "plan_type_id": str(world["comprehensive"].id),
        "start_date": _iso(TODAY),
        "tenure_months": 12,
    }
    data.update(body)
    return _as(user or world["planner_a"]).post(f"{world['amc']}/", data, format="json")


def _status(world, user, plan_id, to, reason=""):
    return _as(user).post(
        f"{world['amc']}/{plan_id}/status/", {"status": to, "reason": reason}, format="json"
    )


class TestMakingOne:
    def test_the_record(self, world):
        response = _make(world, notes="Gate code 4411")

        assert response.status_code == status.HTTP_201_CREATED, response.json()
        body = response.json()
        assert body["amc_no"].startswith("AMC/DLA/")
        assert body["customer"]["name"] == "Narang Plastics"
        assert [a["name"] for a in body["assets"]] == ["Narang RO - Peenya", "Narang RO - Hosur"]
        assert (body["plan_type"]["name"], body["tenure_months"], body["state"]) == (
            "Comprehensive",
            12,
            "ACTIVE",
        )
        assert (body["start_date"], body["end_date"]) == (
            _iso(TODAY),
            _iso(services.amc_end_date(TODAY, 12)),
        )
        # The contract only (the split, 2026-12-07).
        for gone in ("frequency", "items", "visits", "next_visit", "visits_done"):
            assert gone not in body
        assert body["notes"] == "Gate code 4411"
        assert [h["to"] for h in body["history"]] == ["ACTIVE"]
        assert body["created_by_name"] == "Meena"

    def test_the_services_refusals_reach_the_client(self, world):
        assert _make(world, asset_ids=[]).status_code == 422
        assert _make(world, asset_ids=[str(world["ravis"].id)]).status_code == 422
        assert _make(world, tenure_months=7).status_code == 422
        assert _make(world, start_date=None).status_code == 422
        assert _make(world).status_code == status.HTTP_201_CREATED
        clash = _make(world, asset_ids=[str(world["hosur"].id)])
        assert clash.status_code == status.HTTP_409_CONFLICT
        assert clash.json()["code"] == "asset_already_under_amc"

    def test_an_upcoming_plan_says_so(self, world):
        start = TODAY + datetime.timedelta(days=10)
        body = _make(world, start_date=_iso(start), tenure_months=3).json()
        assert (body["state"], body["tenure_months"]) == ("UPCOMING", 3)


class TestEditing:
    def test_a_new_tenure_moves_the_end_and_the_customer_is_fixed(self, world):
        made = _make(world).json()
        url = f"{world['amc']}/{made['id']}/"

        body = _as(world["planner_a"]).patch(url, {"tenure_months": 24}, format="json")
        assert body.status_code == 200, body.json()
        assert body.json()["end_date"] == _iso(services.amc_end_date(TODAY, 24))

        locked = _as(world["planner_a"]).patch(
            url, {"customer_id": str(world["walk_in"].id)}, format="json"
        )
        assert locked.status_code == status.HTTP_409_CONFLICT
        assert locked.json()["code"] == "customer_locked"

    def test_cancel_then_take_back(self, world):
        made = _make(world).json()
        assert _status(world, world["planner_a"], made["id"], "CANCELLED").status_code == 422
        cancelled = _status(world, world["planner_a"], made["id"], "CANCELLED", "Customer left")
        assert cancelled.json()["state"] == "CANCELLED"
        back = _status(world, world["planner_a"], made["id"], "ACTIVE")
        assert back.json()["state"] == "ACTIVE"


class TestPermissions:
    def test_making_editing_deleting_need_their_own(self, world):
        assert _make(world, user=world["viewer_a"]).status_code == status.HTTP_403_FORBIDDEN
        made = _make(world).json()
        url = f"{world['amc']}/{made['id']}/"
        viewer = _as(world["viewer_a"])
        assert viewer.get(url).status_code == 200
        assert viewer.patch(url, {"notes": "x"}, format="json").status_code == 403
        assert viewer.delete(url).status_code == 403
        assert _as(world["planner_a"]).delete(url).status_code == status.HTTP_204_NO_CONTENT

    def test_cancelling_needs_cancel_taking_back_needs_update(self, world):
        made = _make(world).json()
        keeper = world["keeper_a"]  # view + update, no cancel
        assert _status(world, keeper, made["id"], "CANCELLED", "No").status_code == 403
        assert _status(world, world["planner_a"], made["id"], "CANCELLED", "No").status_code == 200
        assert _status(world, world["viewer_a"], made["id"], "ACTIVE").status_code == 403
        assert _status(world, keeper, made["id"], "ACTIVE").status_code == 200

    def test_no_built_in_role_holds_amc_plan_permissions(self, world):
        for role in Role.objects.filter(
            app_id=AppCode.DMS, organization_id__isnull=True
        ).exclude(code__in=["dms.owner", "dms.admin"]):
            # DMS Owner / DMS Admin hold every DMS permission (2026-12-17).
            held = set(role.permissions.values_list("code", flat=True))
            assert not held & set(AMC_PERMISSIONS), role.code


class TestWhoSeesIt:
    def test_another_dealers_plan_does_not_exist_for_you(self, world):
        made = _make(world).json()
        other = _as(world["planner_b"])
        url = f"{world['amc']}/{made['id']}/"
        assert other.get(url).status_code == 404
        assert other.patch(url, {"notes": "x"}, format="json").status_code == 404
        assert other.delete(url).status_code == 404
        assert _status(world, world["planner_b"], made["id"], "CANCELLED", "x").status_code == 404
        assert other.get(f"{world['amc']}/").json() == []
        assert len(_as(world["boss_a"]).get(f"{world['amc']}/").json()) == 1


class TestTheAssetSaysItsAmc:
    """The owner's three questions, answered on the machine itself (2026-12-04)."""

    def _asset(self, world, user, name):
        return _as(user).get(f"{world['assets']}/{world[name].id}/").json()

    def test_type_and_period(self, world):
        made = _make(world, plan_type_id=str(world["labour_only"].id)).json()

        amc = self._asset(world, world["planner_a"], "peenya")["amc"]
        assert amc == {
            "plan": {"id": made["id"], "amc_no": made["amc_no"]},
            "state": "ACTIVE",
            "plan_type": {
                "id": str(world["labour_only"].id),
                "name": "Non-Comprehensive",
                "covers_parts": False,
            },
            "start_date": made["start_date"],
            "end_date": made["end_date"],
        }
        # A machine on no plan, and the list says the same as the record.
        assert self._asset(world, world["planner_a"], "ravis")["amc"] is None
        rows = {row["name"]: row["amc"] for row in _as(world["planner_a"]).get(
            f"{world['assets']}/"
        ).json()}
        assert rows["Narang RO - Hosur"]["state"] == "ACTIVE"
        assert rows["Ravi's RO"] is None

    def test_a_cancelled_plan_is_no_cover(self, world):
        made = _make(world).json()
        _status(world, world["planner_a"], made["id"], "CANCELLED", "Customer left")
        assert self._asset(world, world["planner_a"], "peenya")["amc"] is None

    def test_the_plan_is_named_only_for_somebody_who_may_see_it(self, world):
        # The boss makes it: the planner (below) sees the machine but not the plan.
        _make(world, user=world["boss_a"])
        amc = self._asset(world, world["planner_a"], "peenya")["amc"]
        assert amc["state"] == "ACTIVE"
        assert amc["plan"] is None


class TestPickers:
    def _choices(self, world, kind, **params):
        return _as(world["planner_a"]).get(f"{world['amc']}/choices/{kind}/", params)

    def test_customers_and_their_assets(self, world):
        customers = {row["name"] for row in self._choices(world, "customer").json()}
        assert {"Narang Plastics", "Walk-in Ravi"} <= customers
        assets = self._choices(world, "asset", customer_id=str(world["narang"].id)).json()
        assert {row["name"] for row in assets} == {"Narang RO - Peenya", "Narang RO - Hosur"}
        # No "item" picker any more: what a visit does is Scheduled Maintenance's.
        assert self._choices(world, "item").status_code == 404
        assert self._choices(world, "nonsense").status_code == 404
