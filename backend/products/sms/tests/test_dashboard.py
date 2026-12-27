# ruff: noqa: F811 -- the fixtures are imported from the Services tests
"""
SMS DASHBOARD (the owner, 2026-12-24): each number means what the list it opens means.
"""

from __future__ import annotations

import datetime

import pytest
from rest_framework.test import APIClient

from conftest import TEST_TENANT_ALIAS, subscribe
from core.accounts.models import User
from products.sms import selectors
from products.sms.site_services import services
from products.sms.site_services.models import ServiceRequest, WorkOrder
from products.sms.site_services.tests.test_appointments import _book, job  # noqa: F401
from products.sms.site_services.tests.test_maintenance_schedules import (  # noqa: F401
    DAY,
    _schedule,
    sm,
)
from products.sms.site_services.tests.test_requests import (  # noqa: F401 -- fixtures
    ME,
    TODAY,
    _request,
    tenant,
    world,
)

pytestmark = pytest.mark.django_db(databases=["default", TEST_TENANT_ALIAS])


def overdue(model, record, days):
    """Dates may not be set in the past, so time is moved instead."""
    model.all_territories.filter(id=record.id).update(due_date=TODAY - days * DAY)


def test_an_organisation_with_no_service_work_shows_zeros(world):
    data = selectors.dashboard(today=TODAY)

    assert data["requests"] == {"open": 0, "new": 0, "overdue": 0}
    assert data["work_orders"] == {"open": 0, "in_progress": 0, "overdue": 0}
    assert data["visits"] == {"today": 0, "overdue": 0, "unassigned": 0}
    assert data["assets"] == {"active": 2, "under_amc": 0}
    assert data["needs_action"] == data["upcoming_visits"] == data["amc_ending"] == []


def test_open_and_overdue_requests_and_what_needs_action_first(world):
    late = _request(world, summary="Pump tripping")
    overdue(ServiceRequest, late, 2)
    critical = _request(world, summary="Plant stopped", priority="CRITICAL")
    _request(world, summary="Annual check", due_date=TODAY + 5 * DAY)
    gone = _request(world, summary="Wrong number")
    services.set_request_status(
        request_id=gone.id, actor_user_id=ME, status="CANCELLED", reason="Not ours"
    )

    data = selectors.dashboard(today=TODAY)

    assert data["requests"] == {"open": 3, "new": 3, "overdue": 1}
    assert [(r["number"], r["days_late"]) for r in data["needs_action"]] == [
        (late.request_no, 2),
        (critical.request_no, 0),
    ]


def test_a_request_with_a_work_order_is_listed_once_as_the_work_order(world):
    request = _request(world)
    work_order = services.convert_request_to_work_order(
        request_id=request.id,
        actor_user_id=ME,
    )
    overdue(ServiceRequest, request, 3)
    overdue(WorkOrder, work_order, 3)

    rows = selectors.dashboard(today=TODAY)["needs_action"]

    assert [(r["kind"], r["number"]) for r in rows] == [("work_order", work_order.wo_no)]


def test_todays_visits_leave_out_a_cancelled_one_and_name_the_technician(job):
    visit = _book(job, scheduled_date=TODAY)

    data = selectors.dashboard(today=TODAY)
    assert data["visits"] == {"today": 1, "overdue": 0, "unassigned": 0}
    [row] = data["upcoming_visits"]
    assert (row["sa_no"], row["technician"], row["customer"]) == (
        visit.sa_no,
        "ravi",
        "Narang Plastics",
    )

    services.set_appointment_status(
        appointment_id=visit.id, actor_user_id=ME, status="CANCELLED", reason="Closed today"
    )
    data = selectors.dashboard(today=TODAY)
    assert data["visits"]["today"] == 0
    assert data["upcoming_visits"] == []


def test_plans_ending_soon_and_missed_maintenance(sm):
    schedule = _schedule(sm, first_visit_date=TODAY - DAY, frequency="MONTHLY")

    data = selectors.dashboard(today=TODAY)
    assert data["amc"] == {"active": 1, "ending": 0}
    assert data["assets"]["under_amc"] == 2
    assert data["maintenance"]["missed"] == 1
    assert [(r["sm_no"], r["date"]) for r in data["missed_visits"]] == [
        (schedule.sm_no, TODAY - DAY)
    ]

    last_day = sm["plan"].end_date
    ending = selectors.dashboard(today=last_day - datetime.timedelta(days=10))
    assert ending["amc"] == {"active": 1, "ending": 1}
    assert ending["amc_ending"][0]["days_left"] == 10


def test_the_number_of_queries_does_not_grow_with_the_schedules(sm, django_assert_max_num_queries):
    _schedule(sm, frequency="MONTHLY")
    _schedule(sm, frequency="MONTHLY", asset_id=sm["hosur_ro"].id)

    with django_assert_max_num_queries(20, using=TEST_TENANT_ALIAS):
        selectors.dashboard(today=TODAY)


def test_the_endpoint_answers_a_member_and_hides_from_a_stranger(sm):
    subscribe(sm["org"], "sms")  # ME owns it, and an owner opens what it buys
    member = APIClient()
    member.force_authenticate(user=User.objects.get(id=ME))
    url = "/api/v1/orgs/requests-org/sms/dashboard/"
    assert member.get(url).json()["assets"]["active"] == 3

    stranger = APIClient()
    stranger.force_authenticate(
        user=User.objects.create_user(email="stranger@else.test", password="x" * 20)
    )
    assert stranger.get(url).status_code == 404
