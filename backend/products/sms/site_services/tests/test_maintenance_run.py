"""
THE DAILY SCHEDULED MAINTENANCE RUN (the owner, 2026-12-08): a Linux timer at
00:30 India time runs `manage.py make_due_maintenance`, which makes the WORK
ORDER and an UNASSIGNED APPOINTMENT of every visit due within TWO DAYS.

Pinned here:
- a visit is made exactly when it is two days (or less) away -- not three --
  from the template, filed where the schedule lives, IN THE RESPONSIBLE
  PERSON'S NAME, linked to its schedule and date; its appointment is
  unassigned, on the visit's date, at the template's times, booking every
  service line; running twice makes nothing more;
- a date already PASSED is never made (it is MISSED, a person decides);
- the OWNER must be able to see the schedule's territory (placed
  there or above, or the owner) -- checked when named, and again by the run,
  which skips a schedule whose person left or moved;
- one visit that cannot be made (an inactive item, a closed territory) is
  skipped with why, and every other schedule still runs;
- no appointment when the template has no times or no service, and the work
  order says why; a cancelled plan makes nothing.
"""

from __future__ import annotations

import datetime
import io
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.utils import timezone

from conftest import TEST_TENANT_ALIAS, run_app_at
from core.accounts.models import User
from core.organizations.models import (
    Membership,
    MembershipStatus,
    Organization,
    Territory,
    UnitStatus,
)
from core.organizations.services import add_territory, grant_app_access
from core.permissions.models import AppCode, Role
from products.dms.sales.models import ItemType, ProductCatalog
from products.sms.site_services import services
from products.sms.site_services.models import (
    AppointmentStatus,
    MaintenanceSchedule,
    ServiceAppointment,
    WorkOrder,
    WorkOrderStatus,
)
from products.sms.site_services.tests.test_maintenance_schedules import (  # noqa: F401
    DAY,
    START,
    _schedule,
    sm,
)
from products.sms.site_services.tests.test_requests import (  # noqa: F401 -- fixtures
    ME,
    TODAY,
    tenant,
    world,
)
from shared.exceptions import ConflictError, InvalidInputError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


def _person(org, email, place) -> User:
    user = User.objects.create_user(email=email, password="x-Strong-pass-1", first_name=email[:5])
    membership = Membership.objects.create(
        user=user, organization=org, status=MembershipStatus.ACTIVE
    )
    run_app_at(AppCode.SMS, place)
    grant_app_access(
        membership=membership,
        app=AppCode.SMS,
        role=Role.objects.get(code="sms.admin"),
        territories=[place],
    )
    return user


def _run(sm, today=TODAY):  # noqa: F811
    return services.make_due_maintenance(organization=sm["org"], today=today)


def _made(schedule) -> list[WorkOrder]:
    return list(WorkOrder.all_territories.filter(schedule=schedule).order_by("scheduled_for"))


class TestTheRun:
    def test_two_days_ahead_it_makes_the_work_order_and_an_unassigned_appointment(
        self, sm  # noqa: F811
    ):
        part = ProductCatalog.all_territories.create(
            shared=True,
            name="Filter cartridge", item_type=ItemType.GOODS, base_price=Decimal("450")
        )
        visit = TODAY + 2 * DAY
        schedule = _schedule(
            sm,
            first_visit_date=visit,
            items=[
                {"product_id": sm["cleaning"].id, "quantity": 2, "description": "Both"},
                {"product_id": part.id, "quantity": 1},
            ],
        )

        report = _run(sm)

        [work_order] = _made(schedule)
        assert report.made == [(schedule.sm_no, visit, work_order.wo_no)]
        assert report.skipped == []
        assert (work_order.scheduled_for, work_order.territory_id) == (visit, sm["here"].id)
        assert (work_order.preferred_date, work_order.due_date) == (visit, visit)
        assert work_order.created_by_user_id == ME  # the owner
        assert (work_order.customer_id, work_order.summary) == (
            sm["narang"].id,
            "Quarterly service",
        )
        assert [a.asset_id for a in work_order.work_order_assets.all()] == [sm["peenya_ro"].id]
        lines = {line.item_name: line for line in work_order.items.all()}
        assert lines["Membrane cleaning"].locked_base_price == Decimal("2000")
        assert lines["Membrane cleaning"].quantity == 2
        assert "Made automatically by" in work_order.history[0]["reason"]

        [appointment] = ServiceAppointment.all_territories.filter(work_order=work_order)
        assert appointment.technician_user_id is None
        assert appointment.status == AppointmentStatus.SCHEDULED
        assert (appointment.scheduled_date, appointment.start_time, appointment.end_time) == (
            visit,
            datetime.time(10, 0),
            datetime.time(13, 0),
        )
        assert appointment.notes == "Carry a spare filter"
        assert appointment.territory_id == sm["here"].id
        booked = {line.work_order_item.item_name for line in appointment.lines.all()}
        assert booked == {"Membrane cleaning"}  # the service, never the part

    def test_three_days_ahead_is_not_yet_and_a_second_run_makes_nothing_more(
        self, sm  # noqa: F811
    ):
        schedule = _schedule(sm, first_visit_date=TODAY + 3 * DAY)
        assert _run(sm).made == []
        assert _made(schedule) == []

        assert len(_run(sm, today=TODAY + DAY).made) == 1
        assert _run(sm, today=TODAY + DAY).made == []
        assert len(_made(schedule)) == 1

    def test_a_passed_date_is_missed_never_made(self, sm):  # noqa: F811
        schedule = _schedule(sm, first_visit_date=TODAY - DAY)
        report = _run(sm)
        # Not tried at all -- missed is not a failure to log.
        assert (report.made, report.skipped) == ([], [])
        assert _made(schedule) == []
        # And the one-visit service refuses it too, whoever calls it.
        with pytest.raises(ConflictError, match="has passed"):
            services.make_maintenance_visit(
                organization=sm["org"], schedule_id=schedule.id, visit_date=TODAY - DAY
            )

    def test_a_cancelled_plan_makes_nothing(self, sm):  # noqa: F811
        schedule = _schedule(sm, first_visit_date=TODAY + DAY)
        services.cancel_amc_plan(plan_id=sm["plan"].id, actor_user_id=ME, reason="Lost")
        assert _run(sm).made == []
        assert _made(schedule) == []


class TestNoAppointment:
    def test_no_times_on_the_template_makes_the_work_order_alone_and_says_why(
        self, sm  # noqa: F811
    ):
        schedule = _schedule(
            sm, first_visit_date=TODAY + DAY, start_time=None, end_time=None
        )
        _run(sm)
        [work_order] = _made(schedule)
        assert not ServiceAppointment.all_territories.filter(work_order=work_order).exists()
        assert "no start and end time" in work_order.history[-1]["reason"]

    def test_parts_only_makes_the_work_order_alone(self, sm):  # noqa: F811
        part = ProductCatalog.all_territories.create(
            shared=True,
            name="Filter cartridge", item_type=ItemType.GOODS, base_price=Decimal("450")
        )
        schedule = _schedule(
            sm, first_visit_date=TODAY + DAY, items=[{"product_id": part.id, "quantity": 1}]
        )
        _run(sm)
        [work_order] = _made(schedule)
        assert not ServiceAppointment.all_territories.filter(work_order=work_order).exists()
        assert "no service to book" in work_order.history[-1]["reason"]


class TestOneVisitNeverStopsTheRest:
    def test_an_inactive_item_skips_that_visit_and_the_other_schedule_still_runs(
        self, sm  # noqa: F811
    ):
        broken = _schedule(sm, first_visit_date=TODAY + DAY)
        fine = _schedule(
            sm,
            first_visit_date=TODAY + DAY,
            asset_id=sm["hosur_ro"].id,
            items=[{"product_id": sm["cleaning"].id, "quantity": 1}],
        )
        retired = ProductCatalog.all_territories.create(
            shared=True,
            name="Old kit", item_type=ItemType.SERVICE, base_price=Decimal("1")
        )
        services.update_maintenance_schedule(
            schedule_id=broken.id,
            actor_user_id=ME,
            items=[{"product_id": retired.id, "quantity": 1}],
        )
        ProductCatalog.all_territories.filter(id=retired.id).update(is_active=False)

        report = _run(sm)

        assert [made[0] for made in report.made] == [fine.sm_no]
        [(sm_no, visit, reason)] = report.skipped
        assert (sm_no, visit) == (broken.sm_no, TODAY + DAY)
        assert "no longer exists" in reason
        assert _made(broken) == []  # nothing half made
        # The next day's run tries again.
        ProductCatalog.all_territories.filter(id=retired.id).update(is_active=True)
        assert [made[0] for made in _run(sm).made] == [broken.sm_no]

    def test_a_closed_territory_is_skipped(self, sm):  # noqa: F811
        schedule = _schedule(sm, first_visit_date=TODAY + DAY)
        Territory.objects.filter(id=sm["here"].id).update(status=UnitStatus.DISABLED)
        report = _run(sm)
        assert report.made == []
        assert [s[0] for s in report.skipped] == [schedule.sm_no]
        assert _made(schedule) == []


class TestTheResponsiblePerson:
    def test_the_creator_unless_another_is_named_who_can_see_the_territory(
        self, sm  # noqa: F811
    ):
        org = sm["org"]
        at_dealer = _person(org, "dealer@example.com", sm["here"])
        at_root = _person(org, "head@example.com", Territory.objects.root_for(org))
        at_sibling = _person(org, "hosur@example.com", sm["elsewhere"])
        branch = add_territory(
            organization=org, kind="branch", name="Peenya Branch",
            parent_id=sm["here"].id, code="PNYB",
        )
        below = _person(org, "branch@example.com", branch)

        assert _schedule(sm).owner_user_id == ME
        for ok in (at_dealer, at_root):
            assert _schedule(sm, owner_user_id=ok.id).owner_user_id == ok.id
        # A sibling, or somebody BELOW the schedule's territory, cannot see its
        # work orders, so cannot be responsible for them.
        for refused in (at_sibling, below):
            with pytest.raises(InvalidInputError, match="must be able to see"):
                _schedule(sm, owner_user_id=refused.id)

    def test_the_run_makes_it_for_somebody_who_holds_sms_alone(self, sm):  # noqa: F811
        """Asked of SMS's people, not DMS's (2026-12-24): the owner, in both, would not tell."""
        rahul = _person(sm["org"], "rahul@example.com", sm["here"])
        schedule = _schedule(sm, first_visit_date=TODAY + DAY, owner_user_id=rahul.id)

        assert _run(sm).skipped == []

        [work_order] = _made(schedule)
        assert work_order.created_by_user_id == rahul.id

    def test_the_run_makes_it_in_their_name_and_skips_when_they_left(self, sm):  # noqa: F811
        org = sm["org"]
        rahul = _person(org, "rahul@example.com", sm["here"])
        schedule = _schedule(sm, first_visit_date=TODAY + DAY, owner_user_id=rahul.id)

        Membership.objects.filter(user=rahul).update(status=MembershipStatus.DISABLED)
        report = _run(sm)
        assert report.made == []
        assert "can no longer see" in report.skipped[0][2]

        # Edit names another; the next run makes it in their name.
        services.update_maintenance_schedule(
            organization=org, schedule_id=schedule.id, actor_user_id=ME, owner_user_id=ME
        )
        _run(sm)
        [work_order] = _made(schedule)
        assert work_order.created_by_user_id == ME


class TestTheCommand:
    def test_plan_makes_nothing_and_the_run_makes_the_visit(self, sm):  # noqa: F811
        schedule = _schedule(sm, first_visit_date=TODAY + 2 * DAY)
        # The command runs only provisioned organisations.
        Organization.objects.filter(id=sm["org"].id).update(provisioned_at=timezone.now())
        out = io.StringIO()
        call_command("make_due_maintenance", "--plan", stdout=out)
        assert f"{schedule.sm_no} would make" in out.getvalue()
        assert _made(schedule) == []

        out = io.StringIO()
        call_command("make_due_maintenance", stdout=out)
        [work_order] = _made(schedule)
        assert f"made {work_order.wo_no}" in out.getvalue()
        assert work_order.status == WorkOrderStatus.NEW
        assert MaintenanceSchedule.all_territories.get(id=schedule.id).status == "ACTIVE"
