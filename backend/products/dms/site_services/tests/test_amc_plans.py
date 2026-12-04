"""
AMC plans, step 1 (Zoho FSM's Scheduled Maintenance; the owner, 2026-12-04):
the record and its rules. Services only.

Pinned here: the AMC/<code>/<FY>/<NNNN> number; a customer and ONE OR MORE of
its active assets; the type, a start date and a TENURE (the end date worked
out, never typed -- 2026-12-04) and a fixed frequency; the planned
visits -- the first on the start date, then one every N months counted from
the start, inside the period; NO DOUBLE COVER of an asset (a cancelled plan
does not count; a renewal starting after the old end is fine; a plan the
person may not see is not named); the customer fixed once made; a new period
or frequency redraws only the Planned visits; cancel with a reason, restore
re-checked; delete refused once a visit is done; an asset on a plan is not
deleted; the state (Upcoming / Active / Expired / Cancelled) worked out.
"""

from __future__ import annotations

import datetime

import pytest

from conftest import TEST_TENANT_ALIAS
from products.dms.sales.models import ItemType, ProductCatalog
from products.dms.site_services import services
from products.dms.site_services.models import (
    AmcPlan,
    AmcPlanStatus,
    AmcVisitStatus,
)
from products.dms.site_services.services import (
    add_months,
    amc_end_date,
    amc_plan_state,
    amc_visit_dates,
)
from products.dms.site_services.tests.test_requests import (  # noqa: F401 -- fixtures
    COLLEAGUE,
    FY,
    ME,
    tenant,
    world,
)
from shared.base_models import people_scope
from shared.exceptions import ConflictError, InvalidInputError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

D = datetime.date


@pytest.fixture
def amc(world):  # noqa: F811
    """The world, plus a second Narang machine and a quarterly service item."""
    second = services.create_asset(
        territory_id=world["here"].id,
        actor_user_id=ME,
        item_id=world["peenya_ro"].item_id,
        customer_id=world["narang"].id,
        name="Narang RO - Hosur",
        city="Hosur",
    )
    quarterly = ProductCatalog.all_territories.create(
        name="Quarterly service", item_type=ItemType.SERVICE
    )
    return {**world, "hosur_ro": second, "quarterly": quarterly}


def _plan(amc, **overrides) -> AmcPlan:
    data = {
        "territory_id": amc["here"].id,
        "actor_user_id": ME,
        "customer_id": amc["narang"].id,
        "asset_ids": [amc["peenya_ro"].id, amc["hosur_ro"].id],
        "amc_type": "COMPREHENSIVE",
        "start_date": D(2026, 4, 1),
        "tenure_months": 12,  # ends 31 Mar 2027
        "frequency": "QUARTERLY",
    }
    data.update(overrides)
    return services.create_amc_plan(**data)


def _dates(plan):
    return [(v.visit_no, v.due_date) for v in plan.visits.order_by("visit_no")]


class TestVisitDates:
    def test_quarterly_for_a_year_is_four_visits_from_the_start(self):
        assert amc_visit_dates(D(2026, 4, 1), D(2027, 3, 31), "QUARTERLY") == [
            D(2026, 4, 1),
            D(2026, 7, 1),
            D(2026, 10, 1),
            D(2027, 1, 1),
        ]

    def test_counted_from_the_start_so_a_short_month_does_not_drift(self):
        assert amc_visit_dates(D(2026, 1, 31), D(2026, 4, 30), "MONTHLY") == [
            D(2026, 1, 31),
            D(2026, 2, 28),
            D(2026, 3, 31),
            D(2026, 4, 30),
        ]
        assert add_months(D(2027, 11, 30), 3) == D(2028, 2, 29)  # a leap year

    def test_the_end_day_counts_and_a_one_day_plan_has_one_visit(self):
        assert amc_visit_dates(D(2026, 1, 1), D(2026, 7, 1), "HALF_YEARLY") == [
            D(2026, 1, 1),
            D(2026, 7, 1),
        ]
        assert amc_visit_dates(D(2026, 5, 5), D(2026, 5, 5), "YEARLY") == [D(2026, 5, 5)]


class TestTheEndDate:
    """The owner, 2026-12-04: a tenure from the start date; the end is worked out."""

    def test_the_day_before_the_same_date_that_many_months_later(self):
        assert amc_end_date(D(2026, 12, 4), 12) == D(2027, 12, 3)
        assert amc_end_date(D(2026, 4, 1), 3) == D(2026, 6, 30)
        assert amc_end_date(D(2026, 4, 1), 60) == D(2031, 3, 31)
        assert amc_end_date(D(2026, 1, 1), 9) == D(2026, 9, 30)

    def test_a_date_a_short_month_lacks_runs_to_that_months_end(self):
        assert amc_end_date(D(2026, 1, 31), 3) == D(2026, 4, 30)
        assert amc_end_date(D(2026, 8, 31), 6) == D(2027, 2, 28)
        assert amc_end_date(D(2028, 2, 29), 12) == D(2029, 2, 28)
        assert amc_end_date(D(2027, 2, 28), 12) == D(2028, 2, 27)

    def test_it_is_never_typed_and_follows_the_tenure(self, amc):
        plan = _plan(amc, tenure_months=6, end_date=D(2030, 1, 1))
        assert (plan.tenure_months, plan.end_date) == (6, D(2026, 9, 30))
        assert [v.due_date for v in plan.visits.order_by("visit_no")] == [
            D(2026, 4, 1),
            D(2026, 7, 1),
        ]

        services.update_amc_plan(plan_id=plan.id, actor_user_id=ME, tenure_months=24)
        plan.refresh_from_db()
        assert plan.end_date == D(2028, 3, 31)
        assert plan.visits.count() == 8  # quarterly over two years

    def test_only_the_tenures_on_offer(self, amc):
        with pytest.raises(InvalidInputError, match="tenure"):
            _plan(amc, tenure_months=7)


class TestNewPlan:
    def test_numbered_with_its_assets_services_and_visits(self, amc):
        plan = _plan(amc, items=[{"product_id": amc["quarterly"].id, "quantity": 1}])

        assert plan.amc_no == f"AMC/PNY/{FY}/0001"
        assert plan.status == AmcPlanStatus.ACTIVE
        assert {link.asset_id for link in plan.plan_assets.all()} == {
            amc["peenya_ro"].id,
            amc["hosur_ro"].id,
        }
        assert [(i.item_name, i.quantity) for i in plan.items.all()] == [("Quarterly service", 1)]
        assert _dates(plan) == [
            (1, D(2026, 4, 1)),
            (2, D(2026, 7, 1)),
            (3, D(2026, 10, 1)),
            (4, D(2027, 1, 1)),
        ]
        assert {v.status for v in plan.visits.all()} == {AmcVisitStatus.PLANNED}
        assert [h["to"] for h in plan.history] == ["ACTIVE"]

    def test_needs_an_asset_of_its_customer(self, amc):
        with pytest.raises(InvalidInputError, match="at least one"):
            _plan(amc, asset_ids=[])
        with pytest.raises(InvalidInputError, match="not Narang Plastics's asset"):
            _plan(amc, asset_ids=[amc["ravis_ro"].id])
        assert not AmcPlan.all_territories.exists()

    def test_needs_a_whole_period_and_known_choices(self, amc):
        with pytest.raises(InvalidInputError, match="start date"):
            _plan(amc, start_date=None)
        with pytest.raises(InvalidInputError, match="frequency"):
            _plan(amc, frequency="FORTNIGHTLY")
        with pytest.raises(InvalidInputError, match="amc type"):
            _plan(amc, amc_type="GOLD")

    def test_an_inactive_asset_is_not_covered(self, amc):
        services.update_asset(asset_id=amc["hosur_ro"].id, actor_user_id=ME, status="INACTIVE")
        with pytest.raises(InvalidInputError, match="inactive"):
            _plan(amc)


class TestNoDoubleCover:
    def test_an_asset_is_in_one_live_plan_on_any_day(self, amc):
        first = _plan(amc)
        with pytest.raises(ConflictError) as refused:
            _plan(
                amc,
                asset_ids=[amc["hosur_ro"].id],
                start_date=D(2027, 3, 31),  # the first plan's last day
            )
        assert refused.value.code == "asset_already_under_amc"
        assert first.amc_no in str(refused.value)

    def test_a_renewal_after_the_end_and_a_cancelled_plan_are_fine(self, amc):
        first = _plan(amc)
        renewal = _plan(amc, start_date=D(2027, 4, 1))
        assert renewal.amc_no != first.amc_no

        services.cancel_amc_plan(plan_id=first.id, actor_user_id=ME, reason="Wrong period")
        again = _plan(amc, start_date=D(2026, 6, 1), tenure_months=9)
        # Restoring the first now would cover the same machines twice.
        with pytest.raises(ConflictError) as refused:
            services.restore_amc_plan(plan_id=first.id, actor_user_id=ME)
        assert refused.value.code == "asset_already_under_amc"
        assert again.status == AmcPlanStatus.ACTIVE

    def test_a_plan_the_person_may_not_see_still_counts_but_is_not_named(self, amc):
        hidden = _plan(amc, actor_user_id=COLLEAGUE)
        with people_scope(frozenset({ME})), pytest.raises(ConflictError) as refused:
            _plan(amc, asset_ids=[amc["peenya_ro"].id])
        assert "another AMC plan" in str(refused.value)
        assert hidden.amc_no not in str(refused.value)

    def test_an_edit_into_another_plan_is_refused_but_not_by_itself(self, amc):
        first = _plan(amc, asset_ids=[amc["peenya_ro"].id])
        second = _plan(amc, asset_ids=[amc["hosur_ro"].id])
        # Its own period again: no clash with itself.
        services.update_amc_plan(plan_id=first.id, actor_user_id=ME, notes="Gate code 4411")
        with pytest.raises(ConflictError):
            services.update_amc_plan(
                plan_id=second.id,
                actor_user_id=ME,
                asset_ids=[amc["hosur_ro"].id, amc["peenya_ro"].id],
            )


class TestEdit:
    def test_the_customer_is_fixed(self, amc):
        plan = _plan(amc)
        services.update_amc_plan(
            plan_id=plan.id, actor_user_id=ME, customer_id=amc["narang"].id
        )
        with pytest.raises(ConflictError) as refused:
            services.update_amc_plan(
                plan_id=plan.id, actor_user_id=ME, customer_id=amc["walk_in"].id
            )
        assert refused.value.code == "customer_locked"

    def test_a_new_frequency_redraws_only_planned_visits(self, amc):
        plan = _plan(amc)
        done = plan.visits.get(visit_no=1)
        done.status = AmcVisitStatus.DONE
        done.save()

        services.update_amc_plan(plan_id=plan.id, actor_user_id=ME, frequency="HALF_YEARLY")

        plan.refresh_from_db()
        assert [(n, d, v.status) for (n, d), v in zip(
            _dates(plan), plan.visits.order_by("visit_no"), strict=True
        )] == [
            (1, D(2026, 4, 1), AmcVisitStatus.DONE),
            (2, D(2026, 10, 1), AmcVisitStatus.PLANNED),
        ]

    def test_assets_and_services_change(self, amc):
        plan = _plan(amc)
        services.update_amc_plan(
            plan_id=plan.id,
            actor_user_id=ME,
            asset_ids=[amc["hosur_ro"].id],
            items=[{"product_id": amc["quarterly"].id, "quantity": 2}],
        )
        assert [link.asset_id for link in plan.plan_assets.all()] == [amc["hosur_ro"].id]
        assert [i.quantity for i in plan.items.all()] == [2]
        # Nothing about the period changed: the visits stay as they were.
        assert len(_dates(plan)) == 4

    def test_a_cancelled_plan_is_read_only(self, amc):
        plan = _plan(amc)
        services.cancel_amc_plan(plan_id=plan.id, actor_user_id=ME, reason="Customer left")
        with pytest.raises(ConflictError) as refused:
            services.update_amc_plan(plan_id=plan.id, actor_user_id=ME, notes="x")
        assert refused.value.code == "amc_plan_cancelled"


class TestCancelRestoreDelete:
    def test_cancelling_needs_a_reason_and_restoring_takes_it_back(self, amc):
        plan = _plan(amc)
        with pytest.raises(InvalidInputError):
            services.cancel_amc_plan(plan_id=plan.id, actor_user_id=ME, reason="  ")
        cancelled = services.cancel_amc_plan(
            plan_id=plan.id, actor_user_id=ME, reason="Customer left"
        )
        assert (cancelled.status, cancelled.cancel_reason) == ("CANCELLED", "Customer left")

        restored = services.restore_amc_plan(plan_id=plan.id, actor_user_id=ME)
        assert (restored.status, restored.cancel_reason, restored.cancelled_at) == (
            "ACTIVE",
            "",
            None,
        )
        assert [h["to"] for h in restored.history] == ["ACTIVE", "CANCELLED", "ACTIVE"]

    def test_deleted_only_while_no_visit_is_done(self, amc):
        mistake = _plan(amc, asset_ids=[amc["peenya_ro"].id])
        services.delete_amc_plan(plan_id=mistake.id)
        assert not AmcPlan.all_territories.filter(id=mistake.id).exists()

        worked = _plan(amc)
        visit = worked.visits.first()
        visit.status = AmcVisitStatus.DONE
        visit.save()
        with pytest.raises(ConflictError) as refused:
            services.delete_amc_plan(plan_id=worked.id)
        assert refused.value.code == "amc_plan_has_visits_done"

    def test_an_asset_on_a_plan_is_not_deleted(self, amc):
        _plan(amc)
        with pytest.raises(ConflictError) as refused:
            services.delete_asset(asset_id=amc["hosur_ro"].id)
        assert refused.value.code == "asset_on_amc_plans"


class TestState:
    def test_worked_out_from_the_period_and_never_stored(self, amc):
        plan = _plan(amc)
        assert amc_plan_state(plan, D(2026, 3, 31)) == "UPCOMING"
        assert amc_plan_state(plan, D(2026, 4, 1)) == "ACTIVE"
        assert amc_plan_state(plan, D(2027, 3, 31)) == "ACTIVE"
        assert amc_plan_state(plan, D(2027, 4, 1)) == "EXPIRED"
        services.cancel_amc_plan(plan_id=plan.id, actor_user_id=ME, reason="Customer left")
        plan.refresh_from_db()
        assert amc_plan_state(plan, D(2026, 6, 1)) == "CANCELLED"
