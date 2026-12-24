"""
Scheduled Maintenance (the owner, 2026-12-07: the AMC split, step B): the
record and its rules. Services only.

Pinned here: the SM/<code>/<FY>/<NNNN> number; a LIVE AMC plan the person may
see and ONE of its assets (an asset may have two schedules); the interval, the
first visit date (the plan's start unless told; inside the period); a work
order template (summary required, every line an active item) and an
appointment template with NO technician; it lives where its plan lives; plan
and asset fixed once made; cancel with a reason, restore refused while the
plan is cancelled; delete refused once it has made a work order.

ITS DATES ARE WORKED OUT, NEVER STORED -- there is no visit record (the owner,
2026-12-07): a date becomes real when a work order is made for it
(`WorkOrder.schedule` + `scheduled_for`), a CANCELLED work order is a skipped
visit and its date is never offered again, and the database allows one work
order per schedule per date.

And the plan's side: a plan with a schedule is not deleted; an asset a
schedule services is not taken off the plan; the period may not move so that
an Active schedule's first visit falls outside it.
"""

from __future__ import annotations

import datetime
import uuid
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction

from conftest import TEST_TENANT_ALIAS
from core.accounts.models import User
from core.organizations.models import Membership, MembershipStatus
from products.dms.sales.models import ItemType, ProductCatalog
from products.sms.site_services import services
from products.sms.site_services.models import (
    AmcPlan,
    MaintenanceSchedule,
    MaintenanceScheduleItem,
    WorkOrder,
)
from products.sms.site_services.services import (
    due_maintenance_dates,
    maintenance_dates,
    next_maintenance_date,
)
from products.sms.site_services.tests.test_amc_plans import amc_type
from products.sms.site_services.tests.test_requests import (  # noqa: F401 -- fixtures
    COLLEAGUE,
    FY,
    ME,
    TODAY,
    tenant,
    world,
)
from shared.base_models import people_scope
from shared.exceptions import ConflictError, InvalidInputError, NotFoundError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

D = datetime.date
DAY = datetime.timedelta(days=1)
# A plan that is live today: it started a month ago and runs a year.
START = TODAY - 30 * DAY


@pytest.fixture
def sm(world):  # noqa: F811
    """The world, plus a second Narang asset, a service item and a live plan on both assets."""
    hosur = services.create_asset(
        territory_id=world["here"].id,
        actor_user_id=ME,
        item_id=world["peenya_ro"].item_id,
        customer_id=world["narang"].id,
        name="Narang RO - Hosur",
        city="Hosur",
    )
    cleaning = ProductCatalog.all_territories.create(
        shared=True,
        name="Membrane cleaning", item_type=ItemType.SERVICE, base_price=Decimal("2000")
    )
    plan = _plan(world, [world["peenya_ro"].id, hosur.id])
    # ME owns the organisation, so ME may be a schedule's owner
    # (2026-12-08: the creator is, unless another is named).
    org = world["here"].organization
    owner = User.objects.create_user(id=ME, email="me@example.com", password="password123")
    Membership.objects.create(
        user=owner, organization=org, status=MembershipStatus.ACTIVE, is_owner=True
    )
    return {**world, "hosur_ro": hosur, "cleaning": cleaning, "plan": plan, "org": org}


def _plan(w, asset_ids, **overrides) -> AmcPlan:
    data = {
        "territory_id": w["here"].id,
        "actor_user_id": ME,
        "customer_id": w["narang"].id,
        "asset_ids": asset_ids,
        "plan_type_id": amc_type().id,
        "start_date": START,
        "tenure_months": 12,
    }
    data.update(overrides)
    return services.create_amc_plan(**data)


def _schedule(sm, **overrides) -> MaintenanceSchedule:
    data = {
        "organization": sm["org"],
        "actor_user_id": ME,
        "plan_id": sm["plan"].id,
        "asset_id": sm["peenya_ro"].id,
        "frequency": "QUARTERLY",
        "summary": "Quarterly service",
        "start_time": datetime.time(10, 0),
        "end_time": datetime.time(13, 0),
        "appointment_notes": "Carry a spare filter",
        "items": [{"product_id": sm["cleaning"].id, "quantity": 2, "description": "Both"}],
    }
    data.update(overrides)
    return services.create_maintenance_schedule(**data)


def _made_for(sm, schedule: MaintenanceSchedule, day: datetime.date) -> WorkOrder:
    """A work order made for one of the schedule's dates (step E will do this)."""
    work_order = services.create_work_order(
        territory_id=sm["here"].id,
        actor_user_id=ME,
        customer_id=sm["narang"].id,
        asset_ids=[schedule.asset_id],
        summary=schedule.summary,
    )
    WorkOrder.all_territories.filter(id=work_order.id).update(schedule=schedule, scheduled_for=day)
    work_order.refresh_from_db()
    return work_order


class TestDates:
    def test_from_the_first_visit_every_n_months_never_past_the_plans_end(self, sm):
        schedule = _schedule(sm)
        dates = maintenance_dates(schedule)
        assert dates[0] == START
        assert dates[1] == services.add_months(START, 3)
        assert len(dates) == 4
        assert dates[-1] <= sm["plan"].end_date

    def test_a_later_first_visit_starts_the_count_there(self, sm):
        schedule = _schedule(sm, first_visit_date=START + 10 * DAY, frequency="HALF_YEARLY")
        assert maintenance_dates(schedule) == [
            START + 10 * DAY,
            services.add_months(START + 10 * DAY, 6),
        ]

    def test_nothing_is_stored_a_new_interval_simply_works_them_out_again(self, sm):
        schedule = _schedule(sm)
        services.update_maintenance_schedule(
            schedule_id=schedule.id, actor_user_id=ME, frequency="MONTHLY"
        )
        schedule.refresh_from_db()
        assert len(maintenance_dates(schedule)) == 12


class TestDue:
    def test_due_up_to_a_day_and_not_yet_made(self, sm):
        schedule = _schedule(sm)
        second = services.add_months(START, 3)
        assert due_maintenance_dates(schedule, up_to=TODAY) == [START]
        assert due_maintenance_dates(schedule, up_to=second) == [START, second]

        _made_for(sm, schedule, START)
        assert due_maintenance_dates(schedule, up_to=second) == [second]

    def test_a_cancelled_work_order_is_a_skipped_visit_never_offered_again(self, sm):
        schedule = _schedule(sm)
        work_order = _made_for(sm, schedule, START)
        services.set_work_order_status(
            work_order_id=work_order.id,
            actor_user_id=ME,
            status="CANCELLED",
            reason="Customer shut that week",
        )
        assert due_maintenance_dates(schedule, up_to=TODAY) == []

    def test_one_work_order_per_schedule_per_date(self, sm):
        schedule = _schedule(sm)
        _made_for(sm, schedule, START)
        with pytest.raises(IntegrityError), transaction.atomic(using=TEST_TENANT_ALIAS):
            _made_for(sm, schedule, START)

    def test_a_work_order_names_its_date_with_its_schedule(self, sm):
        schedule = _schedule(sm)
        work_order = _made_for(sm, schedule, START)
        work_order.scheduled_for = None
        with pytest.raises(IntegrityError), transaction.atomic(using=TEST_TENANT_ALIAS):
            work_order.save()

    def test_none_while_the_schedule_or_its_plan_is_cancelled_or_the_plan_expired(self, sm):
        schedule = _schedule(sm)
        plan = sm["plan"]
        after_the_end = plan.end_date + DAY
        assert due_maintenance_dates(schedule, up_to=after_the_end, today=after_the_end) == []

        services.cancel_amc_plan(plan_id=plan.id, actor_user_id=ME, reason="Customer left")
        schedule.refresh_from_db()
        assert due_maintenance_dates(schedule, up_to=TODAY) == []
        assert next_maintenance_date(schedule) is None

        services.restore_amc_plan(plan_id=plan.id, actor_user_id=ME)
        services.cancel_maintenance_schedule(
            schedule_id=schedule.id, actor_user_id=ME, reason="Asset moved"
        )
        schedule.refresh_from_db()
        assert due_maintenance_dates(schedule, up_to=TODAY) == []

    def test_the_next_date_is_today_or_later_and_not_yet_made(self, sm):
        schedule = _schedule(sm)
        second = services.add_months(START, 3)
        assert next_maintenance_date(schedule, today=START) == START
        _made_for(sm, schedule, START)
        assert next_maintenance_date(schedule, today=START) == second
        assert next_maintenance_date(schedule, today=START + DAY) == second


class TestNewSchedule:
    def test_numbered_lives_with_its_plan_and_carries_both_templates(self, sm):
        schedule = _schedule(sm)
        assert schedule.sm_no == f"SM/PNY/{FY}/0001"
        assert schedule.territory_id == sm["plan"].territory_id
        assert schedule.first_visit_date == START  # the plan's start, untold
        assert (schedule.work_type, schedule.priority) == ("GENERAL_SERVICE", "MEDIUM")
        assert (schedule.start_time, schedule.end_time) == (
            datetime.time(10, 0),
            datetime.time(13, 0),
        )
        assert not hasattr(schedule, "technician_user_id")
        [line] = MaintenanceScheduleItem.all_territories.filter(schedule=schedule)
        assert (line.product_id, line.quantity, line.description) == (
            sm["cleaning"].id,
            2,
            "Both",
        )
        assert line.territory_id == schedule.territory_id
        assert [h["to"] for h in schedule.history] == ["ACTIVE"]

    def test_one_of_the_plans_assets_and_two_schedules_for_one_asset_are_fine(self, sm):
        with pytest.raises(InvalidInputError):
            _schedule(sm, asset_id=sm["ravis_ro"].id)
        # Covered by ANOTHER plan is not enough: it must be this plan's.
        _plan(sm, [sm["ravis_ro"].id], customer_id=sm["walk_in"].id)
        with pytest.raises(InvalidInputError):
            _schedule(sm, asset_id=sm["ravis_ro"].id)
        with pytest.raises(InvalidInputError):
            _schedule(sm, asset_id=None)
        _schedule(sm)
        overhaul = _schedule(sm, frequency="YEARLY", summary="Yearly overhaul")
        assert overhaul.sm_no == f"SM/PNY/{FY}/0002"

    def test_needs_an_interval_a_summary_and_a_first_visit_inside_the_period(self, sm):
        plan = sm["plan"]
        with pytest.raises(InvalidInputError):
            _schedule(sm, frequency="")
        with pytest.raises(InvalidInputError):
            _schedule(sm, frequency="FORTNIGHTLY")
        with pytest.raises(InvalidInputError):
            _schedule(sm, summary="  ")
        with pytest.raises(InvalidInputError):
            _schedule(sm, first_visit_date=plan.start_date - DAY)
        with pytest.raises(InvalidInputError):
            _schedule(sm, first_visit_date=plan.end_date + DAY)
        assert _schedule(sm, first_visit_date=plan.end_date).first_visit_date == plan.end_date

    def test_the_appointment_ends_after_it_starts(self, sm):
        with pytest.raises(InvalidInputError):
            _schedule(sm, start_time=datetime.time(13, 0), end_time=datetime.time(10, 0))
        assert _schedule(sm, start_time=None, end_time=None).start_time is None

    def test_a_line_is_a_work_order_line_priced_from_the_catalogue(self, sm):
        """THE WORK ORDER'S OWN LINE (the owner, 2026-12-07): HSN and unit from the
        item unless given, margin and tax kept, the base price never stored."""
        sm["cleaning"].hsn_code = "998719"
        sm["cleaning"].unit = "job"
        sm["cleaning"].save()
        schedule = _schedule(
            sm,
            items=[
                {
                    "product_id": sm["cleaning"].id,
                    "quantity": 2,
                    "margin": 10,
                    "gst_rate": 5,
                    "base_price": 1,  # ignored: the catalogue's
                    "description": "Both membranes",
                },
                {"product_id": sm["cleaning"].id, "quantity": 1, "hsn": "1234", "unit": "visit"},
            ],
        )
        first, second = MaintenanceScheduleItem.all_territories.filter(schedule=schedule)
        assert (first.hsn_code, first.unit, first.margin, first.gst_rate) == (
            "998719",
            "job",
            Decimal("10"),
            Decimal("5"),
        )
        assert first.description == "Both membranes"
        assert first.line_type == "SERVICE"
        assert first.total_amount == Decimal("4620.00")  # 2 x 2000 x 1.10 x 1.05
        assert (second.hsn_code, second.unit, second.gst_rate) == ("1234", "visit", Decimal("18"))
        # The catalogue's price moves: the line's total follows it.
        sm["cleaning"].base_price = Decimal("3000")
        sm["cleaning"].save()
        first.refresh_from_db()
        assert first.total_amount == Decimal("6930.00")

    def test_every_line_is_an_active_item_with_a_quantity(self, sm):
        with pytest.raises(InvalidInputError):
            _schedule(sm, items=[{"quantity": 1}])
        with pytest.raises(InvalidInputError):
            _schedule(sm, items=[{"product_id": sm["cleaning"].id, "quantity": 0}])
        sm["cleaning"].is_active = False
        sm["cleaning"].save()
        with pytest.raises(InvalidInputError):
            _schedule(sm)
        assert not MaintenanceSchedule.all_territories.exists()
        assert _schedule(sm, items=[]).items.count() == 0

    def test_only_under_a_live_plan(self, sm):
        expired = _plan(
            sm, [sm["ravis_ro"].id], customer_id=sm["walk_in"].id,
            start_date=TODAY - 400 * DAY,
        )
        with pytest.raises(ConflictError) as refused:
            _schedule(sm, plan_id=expired.id, asset_id=sm["ravis_ro"].id)
        assert refused.value.code == "amc_plan_expired"

        services.cancel_amc_plan(plan_id=sm["plan"].id, actor_user_id=ME, reason="Customer left")
        with pytest.raises(ConflictError) as refused:
            _schedule(sm)
        assert refused.value.code == "amc_plan_cancelled"

    def test_an_upcoming_plan_may_be_scheduled(self, sm):
        later = _plan(
            sm, [sm["ravis_ro"].id], customer_id=sm["walk_in"].id,
            start_date=TODAY + 10 * DAY,
        )
        schedule = _schedule(sm, plan_id=later.id, asset_id=sm["ravis_ro"].id)
        assert schedule.first_visit_date == TODAY + 10 * DAY

    def test_a_plan_the_person_may_not_see_is_not_found(self, sm):
        hidden = _plan(
            sm, [sm["ravis_ro"].id], customer_id=sm["walk_in"].id, actor_user_id=COLLEAGUE
        )
        with people_scope(frozenset({ME})), pytest.raises(NotFoundError):
            _schedule(sm, plan_id=hidden.id, asset_id=sm["ravis_ro"].id)

    def test_seen_like_its_plan_and_by_its_own_people(self, sm):
        """
        Seen like its plan (2026-12-07) -- AND by its own owner and creator
        (2026-12-09: a child with an owner of its own); nobody else.
        """
        hidden = _plan(
            sm, [sm["ravis_ro"].id], customer_id=sm["walk_in"].id, actor_user_id=COLLEAGUE
        )
        schedule = _schedule(sm, plan_id=hidden.id, asset_id=sm["ravis_ro"].id)
        with people_scope(frozenset({uuid.uuid4()})), pytest.raises(NotFoundError):
            services.update_maintenance_schedule(
                schedule_id=schedule.id, actor_user_id=ME, summary="x"
            )
        with people_scope(frozenset({COLLEAGUE})):  # the plan's
            services.update_maintenance_schedule(
                schedule_id=schedule.id, actor_user_id=COLLEAGUE, summary="Seen"
            )
        with people_scope(frozenset({ME})):  # its own creator and owner
            services.update_maintenance_schedule(
                schedule_id=schedule.id, actor_user_id=ME, summary="Mine"
            )


class TestEdit:
    def test_the_plan_and_the_asset_are_fixed(self, sm):
        schedule = _schedule(sm)
        other = _plan(sm, [sm["ravis_ro"].id], customer_id=sm["walk_in"].id)
        with pytest.raises(ConflictError) as refused:
            services.update_maintenance_schedule(
                schedule_id=schedule.id, actor_user_id=ME, plan_id=other.id
            )
        assert refused.value.code == "plan_locked"
        with pytest.raises(ConflictError) as refused:
            services.update_maintenance_schedule(
                schedule_id=schedule.id, actor_user_id=ME, asset_id=sm["hosur_ro"].id
            )
        assert refused.value.code == "asset_locked"
        # The same ones sent back are fine.
        services.update_maintenance_schedule(
            schedule_id=schedule.id,
            actor_user_id=ME,
            plan_id=sm["plan"].id,
            asset_id=sm["peenya_ro"].id,
            summary="Quarterly service, filters too",
        )

    def test_templates_and_lines_change_only_when_given(self, sm):
        schedule = _schedule(sm)
        services.update_maintenance_schedule(
            schedule_id=schedule.id, actor_user_id=ME, priority="HIGH"
        )
        assert MaintenanceScheduleItem.all_territories.filter(schedule=schedule).count() == 1
        services.update_maintenance_schedule(
            schedule_id=schedule.id,
            actor_user_id=ME,
            items=[
                {"product_id": sm["cleaning"].id, "quantity": 1},
                {"product_id": sm["peenya_ro"].item_id, "quantity": 1},
            ],
        )
        schedule.refresh_from_db()
        assert schedule.priority == "HIGH"
        assert MaintenanceScheduleItem.all_territories.filter(schedule=schedule).count() == 2

    def test_a_cancelled_schedule_is_read_only(self, sm):
        schedule = _schedule(sm)
        services.cancel_maintenance_schedule(
            schedule_id=schedule.id, actor_user_id=ME, reason="Asset moved"
        )
        with pytest.raises(ConflictError) as refused:
            services.update_maintenance_schedule(
                schedule_id=schedule.id, actor_user_id=ME, summary="x"
            )
        assert refused.value.code == "schedule_cancelled"


class TestCancelRestoreDelete:
    def test_cancelling_needs_a_reason_and_restoring_takes_it_back(self, sm):
        schedule = _schedule(sm)
        with pytest.raises(InvalidInputError):
            services.cancel_maintenance_schedule(
                schedule_id=schedule.id, actor_user_id=ME, reason=" "
            )
        cancelled = services.cancel_maintenance_schedule(
            schedule_id=schedule.id, actor_user_id=ME, reason="Asset moved"
        )
        assert (cancelled.status, cancelled.cancel_reason) == ("CANCELLED", "Asset moved")
        restored = services.restore_maintenance_schedule(schedule_id=schedule.id, actor_user_id=ME)
        assert (restored.status, restored.cancel_reason, restored.cancelled_at) == (
            "ACTIVE",
            "",
            None,
        )
        assert [h["to"] for h in restored.history] == ["ACTIVE", "CANCELLED", "ACTIVE"]

    def test_restoring_waits_for_its_plan(self, sm):
        schedule = _schedule(sm)
        services.cancel_maintenance_schedule(
            schedule_id=schedule.id, actor_user_id=ME, reason="Asset moved"
        )
        services.cancel_amc_plan(plan_id=sm["plan"].id, actor_user_id=ME, reason="Customer left")
        with pytest.raises(ConflictError) as refused:
            services.restore_maintenance_schedule(schedule_id=schedule.id, actor_user_id=ME)
        assert refused.value.code == "amc_plan_cancelled"

    def test_cancelling_the_plan_leaves_its_schedules_as_they_are(self, sm):
        schedule = _schedule(sm)
        services.cancel_amc_plan(plan_id=sm["plan"].id, actor_user_id=ME, reason="Customer left")
        schedule.refresh_from_db()
        assert schedule.status == "ACTIVE"
        services.restore_amc_plan(plan_id=sm["plan"].id, actor_user_id=ME)
        schedule.refresh_from_db()
        assert due_maintenance_dates(schedule, up_to=TODAY) == [START]

    def test_deleted_until_it_has_made_a_work_order(self, sm):
        mistake = _schedule(sm)
        services.delete_maintenance_schedule(schedule_id=mistake.id)
        assert not MaintenanceSchedule.all_territories.filter(id=mistake.id).exists()
        assert not MaintenanceScheduleItem.all_territories.exists()

        schedule = _schedule(sm)
        _made_for(sm, schedule, START)
        with pytest.raises(ConflictError) as refused:
            services.delete_maintenance_schedule(schedule_id=schedule.id)
        assert refused.value.code == "schedule_has_work_orders"


class TestThePlansSide:
    def test_a_plan_with_a_schedule_is_not_deleted_even_a_cancelled_one(self, sm):
        schedule = _schedule(sm)
        services.cancel_maintenance_schedule(
            schedule_id=schedule.id, actor_user_id=ME, reason="Asset moved"
        )
        with pytest.raises(ConflictError) as refused:
            services.delete_amc_plan(plan_id=sm["plan"].id)
        assert refused.value.code == "amc_plan_has_schedules"

    def test_an_asset_a_schedule_services_stays_on_the_plan(self, sm):
        schedule = _schedule(sm)
        with pytest.raises(ConflictError) as refused:
            services.update_amc_plan(
                plan_id=sm["plan"].id, actor_user_id=ME, asset_ids=[sm["hosur_ro"].id]
            )
        assert refused.value.code == "asset_on_schedule"
        assert schedule.sm_no in str(refused.value)
        # The other asset, with no schedule, may go.
        services.update_amc_plan(
            plan_id=sm["plan"].id, actor_user_id=ME, asset_ids=[sm["peenya_ro"].id]
        )

    def test_the_period_may_not_leave_an_active_first_visit_outside(self, sm):
        schedule = _schedule(sm, first_visit_date=START + 10 * DAY)
        with pytest.raises(ConflictError) as refused:
            services.update_amc_plan(
                plan_id=sm["plan"].id, actor_user_id=ME, start_date=START + 20 * DAY
            )
        assert refused.value.code == "schedule_outside_period"
        assert schedule.sm_no in str(refused.value)

        # A shorter tenure keeps the first visit inside: the dates are worked out again.
        services.update_amc_plan(plan_id=sm["plan"].id, actor_user_id=ME, tenure_months=6)
        schedule.refresh_from_db()
        assert len(maintenance_dates(schedule)) == 2

    def test_a_cancelled_schedule_does_not_hold_the_period(self, sm):
        schedule = _schedule(sm, first_visit_date=START + 10 * DAY)
        services.cancel_maintenance_schedule(
            schedule_id=schedule.id, actor_user_id=ME, reason="Asset moved"
        )
        services.update_amc_plan(
            plan_id=sm["plan"].id, actor_user_id=ME, start_date=START + 20 * DAY
        )
