"""
MISSED VISITS: MAKE IT NOW, SKIP, UNDO SKIP (the owner, 2026-12-08, Q122).

A visit whose date passed with no work order is MISSED -- the daily run never
makes it. A person:
- MAKES IT NOW: its work order and unassigned appointment, dated the day it
  will happen (today or later, picked), still counted as the missed date's
  visit, IN THE RESPONSIBLE PERSON'S NAME (the owner's choice) -- the history
  says who clicked;
- or SKIPS it, with a reason: nothing is made and it is never missed again;
- and UNDO SKIP makes a skipped one missed again.

Each is refused for a date that is not missed (made, skipped, still ahead, not
one of its dates) and on a cancelled schedule; making one late is refused for
a past day and for whatever the daily run refuses.
"""

from __future__ import annotations

import pytest

from conftest import TEST_TENANT_ALIAS
from core.organizations.models import Membership, MembershipStatus
from products.dms.site_services import services
from products.dms.site_services.models import ServiceAppointment, WorkOrder
from products.dms.site_services.services import missed_maintenance_dates
from products.dms.site_services.tests.test_maintenance_run import _person
from products.dms.site_services.tests.test_maintenance_schedules import (  # noqa: F401
    DAY,
    _schedule,
    sm,
)
from products.dms.site_services.tests.test_requests import (  # noqa: F401 -- fixtures
    COLLEAGUE,
    ME,
    TODAY,
    tenant,
    world,
)
from shared.exceptions import ConflictError, InvalidInputError

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])

MISSED = TODAY - DAY


def _missed_schedule(sm, **overrides):  # noqa: F811
    """A monthly schedule whose first visit was yesterday: missed."""
    return _schedule(sm, first_visit_date=MISSED, frequency="MONTHLY", **overrides)


def _make_now(sm, schedule, *, on=TODAY, by=COLLEAGUE, date=MISSED):  # noqa: F811
    return services.make_missed_visit(
        organization=sm["org"],
        schedule_id=schedule.id,
        visit_date=date,
        on_date=on,
        actor_user_id=by,
    )


class TestMakeItNow:
    def test_made_for_the_day_picked_counted_as_the_missed_visit(self, sm):  # noqa: F811
        schedule = _missed_schedule(sm)
        assert missed_maintenance_dates(schedule) == [MISSED]

        work_order = _make_now(sm, schedule, on=TODAY + DAY)

        assert work_order.scheduled_for == MISSED  # which visit it is
        assert (work_order.preferred_date, work_order.due_date) == (TODAY + DAY, TODAY + DAY)
        # In the responsible person's name; the history says who clicked.
        assert work_order.created_by_user_id == ME
        assert work_order.history[0]["by"] == str(COLLEAGUE)
        assert "missed visit of" in work_order.history[0]["reason"]
        [appointment] = ServiceAppointment.all_territories.filter(work_order=work_order)
        assert (appointment.scheduled_date, appointment.technician_user_id) == (
            TODAY + DAY,
            None,
        )
        schedule.refresh_from_db()
        assert schedule.history[-1]["event"] == "visit_made_late"
        assert missed_maintenance_dates(schedule) == []

    def test_not_for_a_past_day_and_only_for_a_missed_visit(self, sm):  # noqa: F811
        schedule = _missed_schedule(sm)
        with pytest.raises(InvalidInputError, match="today or later"):
            _make_now(sm, schedule, on=TODAY - DAY)
        with pytest.raises(InvalidInputError, match="today or later"):
            _make_now(sm, schedule, on=None)
        # Still ahead (next month's), or not one of its dates at all.
        for not_missed in (services.add_months(MISSED, 1), MISSED - DAY):
            with pytest.raises(ConflictError, match="no missed visit"):
                _make_now(sm, schedule, date=not_missed)
        # Made once: not missed any more.
        _make_now(sm, schedule)
        with pytest.raises(ConflictError, match="no missed visit"):
            _make_now(sm, schedule)
        assert WorkOrder.all_territories.filter(schedule=schedule).count() == 1

    def test_refused_on_a_cancelled_schedule_and_when_nobody_can_be_responsible(
        self, sm  # noqa: F811
    ):
        cancelled = _missed_schedule(sm)
        services.cancel_maintenance_schedule(
            schedule_id=cancelled.id, actor_user_id=ME, reason="Moved"
        )
        with pytest.raises(ConflictError, match="cancelled"):
            _make_now(sm, cancelled)

        rahul = _person(sm["org"], "rahul@example.com", sm["here"])
        left = _missed_schedule(sm, asset_id=sm["hosur_ro"].id, responsible_user_id=rahul.id)
        Membership.objects.filter(user=rahul).update(status=MembershipStatus.DISABLED)
        with pytest.raises(ConflictError, match="can no longer see"):
            _make_now(sm, left)
        assert not WorkOrder.all_territories.filter(schedule=left).exists()


class TestSkip:
    def test_skipped_with_a_reason_never_missed_again_and_undo_takes_it_back(
        self, sm  # noqa: F811
    ):
        schedule = _missed_schedule(sm)
        with pytest.raises(InvalidInputError, match="Say why"):
            services.skip_missed_visit(
                schedule_id=schedule.id, visit_date=MISSED, reason="  ", actor_user_id=ME
            )

        services.skip_missed_visit(
            schedule_id=schedule.id, visit_date=MISSED, reason="Plant shut", actor_user_id=ME
        )
        schedule.refresh_from_db()
        assert missed_maintenance_dates(schedule) == []
        assert schedule.skipped_visits[0]["reason"] == "Plant shut"
        assert schedule.history[-1]["event"] == "visit_skipped"
        assert not WorkOrder.all_territories.filter(schedule=schedule).exists()
        # Neither made nor skipped again while skipped.
        with pytest.raises(ConflictError, match="no missed visit"):
            _make_now(sm, schedule)
        with pytest.raises(ConflictError, match="no missed visit"):
            services.skip_missed_visit(
                schedule_id=schedule.id, visit_date=MISSED, reason="Again", actor_user_id=ME
            )

        services.undo_skipped_visit(schedule_id=schedule.id, visit_date=MISSED, actor_user_id=ME)
        schedule.refresh_from_db()
        assert missed_maintenance_dates(schedule) == [MISSED]
        assert schedule.history[-1]["event"] == "skip_undone"
        with pytest.raises(ConflictError, match="is not skipped"):
            services.undo_skipped_visit(
                schedule_id=schedule.id, visit_date=MISSED, actor_user_id=ME
            )

    def test_only_a_missed_visit_is_skipped(self, sm):  # noqa: F811
        schedule = _missed_schedule(sm)
        with pytest.raises(ConflictError, match="no missed visit"):
            services.skip_missed_visit(
                schedule_id=schedule.id,
                visit_date=services.add_months(MISSED, 1),
                reason="Not yet",
                actor_user_id=ME,
            )
