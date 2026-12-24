"""
AMC plans -- THE CONTRACT ONLY (the owner, 2026-12-04; split 2026-12-07): the
record and its rules. Services only.

Pinned here: the AMC/<code>/<FY>/<NNNN> number; a customer and ONE OR MORE of
its active assets; the type, a start date and a TENURE (the end date worked
out, never typed); NO interval, visits or services per visit any more (they
are Scheduled Maintenance's -- sent ones are ignored); NO DOUBLE COVER of an
asset (a cancelled plan does not count; a renewal starting after the old end
is fine; a plan the person may not see is not named); the customer fixed once
made; cancel with a reason, restore re-checked; an asset on a plan is not
deleted; the state (Upcoming / Active / Expired / Cancelled) worked out. The
visit-date sums (`add_months`, `amc_visit_dates`) stay, for Scheduled
Maintenance, and stay pinned here until it moves them.
"""

from __future__ import annotations

import datetime
import uuid

import pytest

from conftest import TEST_TENANT_ALIAS
from products.shared.models import AmcPlanType
from products.sms.site_services import services
from products.sms.site_services.models import AmcPlan, AmcPlanStatus
from products.sms.site_services.services import (
    add_months,
    amc_end_date,
    amc_plan_state,
    amc_visit_dates,
)
from products.sms.site_services.tests.test_requests import (  # noqa: F401 -- fixtures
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


def dms_root():
    """The test's one organisation's DMS root (the head office)."""
    from core.organizations.models import Territory

    roots = list(Territory.objects.filter(is_root=True))
    assert len(roots) == 1, "amc_type() needs exactly one organisation; pass `territory`."
    return roots[0]


def amc_type(name: str = "Comprehensive", territory=None, **fields) -> AmcPlanType:
    """
    One of the organisation's AMC types (2026-12-07), made if missing. Every
    organisation starts with Comprehensive and Non-Comprehensive (`0030`),
    FILED AT THE DMS ROOT AND SHARED (`0032`, `0038`) -- offered everywhere --
    unless `territory` is given.
    """
    plan_type, _ = AmcPlanType.all_territories.get_or_create(
        territory_id=(territory or dms_root()).id,
        name=name,
        defaults={
            "covers_parts": name == "Comprehensive",
            "shared": territory is None,
            **fields,
        },
    )
    return plan_type


@pytest.fixture
def amc(world):  # noqa: F811
    """The world, plus a second Narang asset."""
    second = services.create_asset(
        territory_id=world["here"].id,
        actor_user_id=ME,
        item_id=world["peenya_ro"].item_id,
        customer_id=world["narang"].id,
        name="Narang RO - Hosur",
        city="Hosur",
    )
    return {**world, "hosur_ro": second}


def _plan(amc, **overrides) -> AmcPlan:
    data = {
        "territory_id": amc["here"].id,
        "actor_user_id": ME,
        "customer_id": amc["narang"].id,
        "asset_ids": [amc["peenya_ro"].id, amc["hosur_ro"].id],
        "plan_type_id": amc_type().id,
        "start_date": D(2026, 4, 1),
        "tenure_months": 12,  # ends 31 Mar 2027
    }
    data.update(overrides)
    return services.create_amc_plan(**data)


class TestVisitDates:
    """Scheduled Maintenance's sums (the split, 2026-12-07); kept and pinned meanwhile."""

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

        services.update_amc_plan(plan_id=plan.id, actor_user_id=ME, tenure_months=24)
        plan.refresh_from_db()
        assert plan.end_date == D(2028, 3, 31)

    def test_only_the_tenures_on_offer(self, amc):
        with pytest.raises(InvalidInputError, match="tenure"):
            _plan(amc, tenure_months=7)


class TestNewPlan:
    def test_numbered_with_its_assets_and_nothing_about_visits(self, amc):
        # The split (2026-12-07): an interval or items sent are not the plan's.
        plan = _plan(amc, frequency="QUARTERLY", items=[{"quantity": 1}], notes="Gate 4411")

        assert plan.amc_no == f"AMC/PNY/{FY}/0001"
        assert plan.status == AmcPlanStatus.ACTIVE
        assert {link.asset_id for link in plan.plan_assets.all()} == {
            amc["peenya_ro"].id,
            amc["hosur_ro"].id,
        }
        assert (plan.start_date, plan.end_date, plan.notes) == (
            D(2026, 4, 1),
            D(2027, 3, 31),
            "Gate 4411",
        )
        assert not hasattr(plan, "frequency")
        assert not hasattr(plan, "visits")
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
        with pytest.raises(InvalidInputError, match="AMC type"):
            _plan(amc, plan_type_id=None)
        with pytest.raises(InvalidInputError, match="no longer exists"):
            _plan(amc, plan_type_id=uuid.uuid4())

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

    def test_assets_type_and_period_change(self, amc):
        plan = _plan(amc)
        services.update_amc_plan(
            plan_id=plan.id,
            actor_user_id=ME,
            asset_ids=[amc["hosur_ro"].id],
            plan_type_id=amc_type("Non-Comprehensive").id,
            start_date=D(2026, 5, 1),
        )
        plan.refresh_from_db()
        assert [link.asset_id for link in plan.plan_assets.all()] == [amc["hosur_ro"].id]
        assert (plan.plan_type.name, plan.end_date) == ("Non-Comprehensive", D(2027, 4, 30))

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

    def test_a_plan_made_by_mistake_is_deleted_and_frees_its_assets(self, amc):
        # One with a schedule is refused (test_maintenance_schedules.py).
        mistake = _plan(amc)
        services.delete_amc_plan(plan_id=mistake.id)
        assert not AmcPlan.all_territories.filter(id=mistake.id).exists()
        assert _plan(amc).status == AmcPlanStatus.ACTIVE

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
