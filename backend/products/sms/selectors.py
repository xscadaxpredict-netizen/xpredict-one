"""
SMS DASHBOARD (the owner, 2026-12-24): what the service desk must act on today. The
records and their rules are `site_services`'; every number here means what the matching
filter on its list means, because a tile opens that list.
"""

from __future__ import annotations

import datetime

from django.db.models import Count, Q

from core.accounts.models import User
from products.sms.site_services import selectors as services_selectors
from products.sms.site_services.models import (
    AmcPlan,
    AmcPlanAsset,
    AmcPlanStatus,
    AppointmentReport,
    AppointmentStatus,
    AssetStatus,
    MaintenanceScheduleStatus,
    ReportState,
    RequestPriority,
    RequestStatus,
    ServiceAppointment,
    ServiceRequest,
    WorkOrderStatus,
)
from products.sms.site_services.services import missed_maintenance_dates, next_maintenance_date

#: "Ending soon" and "due soon", as the AMC Plans and Scheduled Maintenance filters say.
SOON = datetime.timedelta(days=30)
ROWS = 8

_OPEN_REQUEST = (RequestStatus.NEW, RequestStatus.IN_PROGRESS)
_OPEN_WORK_ORDER = (WorkOrderStatus.NEW, WorkOrderStatus.IN_PROGRESS)
_OPEN_VISIT = (AppointmentStatus.SCHEDULED, AppointmentStatus.IN_PROGRESS)


def dashboard(*, today: datetime.date, sees: set[str] | None = None) -> dict:
    """
    `sees`: the sections (`request`, `amc_plan`, ...) whose list this person may
    open; None means all of them. A part about any other section is None, so the
    screen leaves its tile out rather than show 0.
    """

    def seen(section: str) -> bool:
        return sees is None or section in sees

    soon = today + SOON
    overdue = Q(due_date__lt=today)
    open_requests = ServiceRequest.objects.filter(status__in=_OPEN_REQUEST)
    open_orders = services_selectors.work_orders_in_sight().filter(status__in=_OPEN_WORK_ORDER)
    data: dict = {
        "requests": None,
        "work_orders": None,
        "visits": None,
        "reports_to_sign": None,
        "amc": None,
        "maintenance": None,
        "assets": None,
        "upcoming_visits": None,
        "needs_action": None,
        "amc_ending": None,
        "missed_visits": None,
    }
    if seen("request"):
        data["requests"] = open_requests.aggregate(
            open=Count("id"),
            new=Count("id", filter=Q(status=RequestStatus.NEW)),
            overdue=Count("id", filter=overdue),
        )
    if seen("work_order"):
        data["work_orders"] = open_orders.aggregate(
            open=Count("id"),
            in_progress=Count("id", filter=Q(status=WorkOrderStatus.IN_PROGRESS)),
            overdue=Count("id", filter=overdue),
        )
    if seen("request") or seen("work_order"):
        data["needs_action"] = _needs_action(
            open_requests if seen("request") else open_requests.none(),
            open_orders if seen("work_order") else open_orders.none(),
            today,
        )
    if seen("service_appointment"):
        open_visits = Q(status__in=_OPEN_VISIT)
        data["visits"] = ServiceAppointment.objects.aggregate(
            today=Count(
                "id", filter=Q(scheduled_date=today) & ~Q(status=AppointmentStatus.CANCELLED)
            ),
            overdue=Count("id", filter=open_visits & Q(scheduled_date__lt=today)),
            unassigned=Count("id", filter=open_visits & Q(technician_user_id__isnull=True)),
        )
        data["upcoming_visits"] = _upcoming_visits(today)
    if seen("service_report"):
        data["reports_to_sign"] = AppointmentReport.objects.filter(status=ReportState.DRAFT).count()
    if seen("amc_plan"):
        live_plans = AmcPlan.objects.filter(
            status=AmcPlanStatus.ACTIVE, start_date__lte=today, end_date__gte=today
        )
        ending = live_plans.filter(end_date__lte=soon).order_by("end_date")
        data["amc"] = {"active": live_plans.count(), "ending": ending.count()}
        data["amc_ending"] = [
            {
                "id": plan.id,
                "amc_no": plan.amc_no,
                "customer": plan.customer.name,
                "plan_type": plan.plan_type.name,
                "end_date": plan.end_date,
                "days_left": (plan.end_date - today).days,
            }
            for plan in ending.select_related("customer", "plan_type")[:ROWS]
        ]
    if seen("maintenance_schedule"):
        schedules = list(
            services_selectors.list_maintenance_schedules(status=MaintenanceScheduleStatus.ACTIVE)
        )
        missed = _missed_visits(schedules, today)
        due_soon = [next_maintenance_date(schedule, today) for schedule in schedules]
        data["maintenance"] = {
            "due": sum(1 for day in due_soon if day and day <= soon),
            "missed": len(missed),
        }
        data["missed_visits"] = missed[:ROWS]
    if seen("asset"):
        machines = services_selectors.assets_in_sight().filter(status=AssetStatus.ACTIVE)
        data["assets"] = {
            "active": machines.count(),
            "under_amc": AmcPlanAsset.all_territories.filter(
                asset__in=machines.values("id"),
                plan__status=AmcPlanStatus.ACTIVE,
                plan__start_date__lte=today,
                plan__end_date__gte=today,
            )
            .order_by()
            .values("asset_id")
            .distinct()
            .count(),
        }
    return data


def _missed_visits(schedules, today: datetime.date) -> list[dict]:
    """Every planned visit that was missed, the longest ago first."""
    return sorted(
        (
            {
                "id": schedule.id,
                "sm_no": schedule.sm_no,
                "customer": schedule.plan.customer.name,
                "asset": schedule.asset.name,
                "date": day,
            }
            for schedule in schedules
            for day in missed_maintenance_dates(schedule, today)
        ),
        key=lambda row: row["date"],
    )


def _upcoming_visits(today: datetime.date) -> list[dict]:
    """The next visits still to be finished, today's first."""
    visits = list(
        ServiceAppointment.objects.filter(status__in=_OPEN_VISIT, scheduled_date__gte=today)
        .select_related("work_order__customer")
        .order_by("scheduled_date", "start_time")[:ROWS]
    )
    people = User.objects.using("default").in_bulk(
        [v.technician_user_id for v in visits if v.technician_user_id]
    )
    rows = []
    for visit in visits:
        person = people.get(visit.technician_user_id)
        rows.append(
            {
                "id": visit.id,
                "sa_no": visit.sa_no,
                "date": visit.scheduled_date,
                "start_time": visit.start_time,
                "status": visit.status,
                "customer": visit.work_order.customer.name,
                "summary": visit.work_order.summary,
                "technician": (
                    f"{person.first_name} {person.last_name}".strip() or person.email
                    if person
                    else ""
                ),
            }
        )
    return rows


def _needs_action(open_requests, open_orders, today: datetime.date) -> list[dict]:
    """
    Open requests and work orders that are overdue or critical, the longest overdue first.
    A request with a live work order is the same job: only its work order is listed.
    """
    urgent = Q(due_date__lt=today) | Q(priority=RequestPriority.CRITICAL)
    orders = list(open_orders.filter(urgent).select_related("customer"))
    covered = set(open_orders.exclude(request=None).values_list("request_id", flat=True))
    requests = open_requests.filter(urgent).exclude(id__in=covered).select_related("customer")
    rows = [
        {
            "kind": kind,
            "id": record.id,
            "number": number,
            "summary": record.summary,
            "customer": record.customer.name,
            "priority": record.priority,
            "due_date": record.due_date,
            "days_late": (
                (today - record.due_date).days if record.due_date and record.due_date < today else 0
            ),
        }
        for kind, records in (("work_order", orders), ("request", requests))
        for record in records
        for number in [record.wo_no if kind == "work_order" else record.request_no]
    ]
    return sorted(rows, key=lambda row: (-row["days_late"], row["number"]))[:ROWS]
