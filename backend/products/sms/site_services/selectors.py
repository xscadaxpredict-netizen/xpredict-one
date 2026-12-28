"""
Read logic for Service.

Queries live here rather than in views, so a list endpoint, an export and a
dashboard tile all share one definition of "the enquiries this user may see".

Unit scoping is not applied here by hand. Service models inherit from
`TerritoryScopedModel`, whose default manager filters by the `allowed_territories`
contextvar --- so `Model.objects` is already scoped to the caller's dealer.
Use `Model.all_territories` only for deliberate fleet-wide reporting, and justify it.
"""

from __future__ import annotations

import uuid

from django.db.models import Exists, OuterRef, Prefetch, Q, QuerySet

from products.shared.dates import quote_today
from products.shared.models import Contact, Customer, ItemType, ProductCatalog
from products.sms.site_services.models import (
    AmcPlan,
    AmcPlanAsset,
    AmcPlanClause,
    AmcPlanStatus,
    AppointmentStatus,
    Asset,
    AssetStatus,
    MaintenanceSchedule,
    MaintenanceScheduleItem,
    MaintenanceScheduleStatus,
    RequestStatus,
    ServiceAppointment,
    ServiceAppointmentLine,
    ServiceRequest,
    WorkOrder,
    WorkOrderAsset,
    WorkOrderItem,
    WorkOrderLineType,
    WorkOrderStatus,
)
from shared.base_models import people_scope, visible_people

# ---------------------------------------------------------------------------
# WHAT A VISIT LETS ITS TECHNICIAN SEE (the owner, 2026-12-26; Q166)
#
# A technician sees THE WORK ORDER AND THE ASSETS of a visit they go on, though
# somebody else made and owns them: TO READ ONLY, AND WITHOUT PRICES. As for
# every record, whoever is above the technician sees what the technician does.
# A cancelled visit, or one given to somebody else, no longer counts.
#
# `only_by_visit` on each row says the visit is the ONLY reason it is seen; the
# serializers leave the prices out of it. Changing one still goes through
# `WorkOrder.objects` / `Asset.objects`, which never include it.
# ---------------------------------------------------------------------------


def _visits_gone_on() -> QuerySet[ServiceAppointment]:
    """The visits, not cancelled, whose technician is the person or below them."""
    visits = ServiceAppointment.objects.exclude(status=AppointmentStatus.CANCELLED)
    people = visible_people.get()
    return visits if people is None else visits.filter(technician_user_id__in=people)


def work_orders_in_sight() -> QuerySet[WorkOrder]:
    """
    Every work order the person may SEE: their own area's and people's, and
    those of the visits they go on -- filed, perhaps, above the technician's
    place, so read past both walls by way of the visit.
    """
    own = Exists(WorkOrder.objects.filter(pk=OuterRef("pk")))
    visited = Exists(_visits_gone_on().filter(work_order=OuterRef("pk")))
    return WorkOrder.all_territories.filter(own | visited).annotate(only_by_visit=~own)


def _work_order_seen(field: str) -> Exists:
    """Whether the work order a row names in `field` is one the person may open."""
    return Exists(work_orders_in_sight().filter(pk=OuterRef(field)))


def assets_in_sight() -> QuerySet[Asset]:
    """Every asset the person may SEE: `work_orders_in_sight()`'s rule, for a visit's assets."""
    own = Exists(Asset.objects.filter(pk=OuterRef("pk")))
    visited = Exists(
        WorkOrderAsset.all_territories.filter(
            asset=OuterRef("pk"), work_order__in=_visits_gone_on().values("work_order")
        )
    )
    return Asset.all_territories.filter(own | visited).annotate(only_by_visit=~own)

# ---------------------------------------------------------------------------
# Assets (Services -> Assets, 2026-12-01)
# ---------------------------------------------------------------------------

#: How many rows a picker sends: enough to choose from, never the whole table.
PICKER_LIMIT = 50


def assets_for_other_apps() -> QuerySet[Asset]:
    """
    THE ASSETS ANOTHER APP MAY CHOOSE FROM (the owner, 2026-12-24) -- SMS's
    answer to DMS Tools (EC Dosing, Feasibility), whose people need not hold SMS.
    Read only: assets are made and changed in SMS alone, and a caller shows only
    what its own page needs.

    BY TERRITORY, WHOEVER MADE THEM: the caller's request has already set which
    territories the person sees IN THAT APP (`allowed_territories`; the manager
    raises if nobody did). Not the people test: service staff record the assets,
    so a salesperson would find almost none of their own.
    """
    with people_scope(None):
        return Asset.objects.select_related("item", "customer").order_by("name")


def list_assets(
    *,
    search: str = "",
    status: str = "",
    item_id: uuid.UUID | str | None = None,
    customer_id: uuid.UUID | str | None = None,
    contact_id: uuid.UUID | str | None = None,
) -> QuerySet[Asset]:
    """
    Every asset the person may see (`assets_in_sight()`), by name.
    `status` ACTIVE / INACTIVE narrows it ("" = all); `search` matches the name,
    serial number, item, customer or contact.
    """
    qs = (
        assets_in_sight()
        .select_related("item", "customer", "contact")
        # ITS AMC (2026-12-04): the live plans covering it, read once for the
        # whole list (`asset_amc()`).
        .prefetch_related(
            Prefetch(
                "amc_plan_links",
                queryset=AmcPlanAsset.all_territories.filter(
                    plan__status=AmcPlanStatus.ACTIVE
                ).select_related("plan__plan_type"),
                to_attr="live_amc_links",
            )
        )
        .order_by("name")
    )
    if status in AssetStatus.values:
        qs = qs.filter(status=status)
    if item_id:
        qs = qs.filter(item_id=item_id)
    if customer_id:
        qs = qs.filter(customer_id=customer_id)
    if contact_id:
        qs = qs.filter(contact_id=contact_id)
    if search:
        qs = qs.filter(
            Q(name__icontains=search)
            | Q(serial_number__icontains=search)
            | Q(item__name__icontains=search)
            | Q(customer__name__icontains=search)
            | Q(contact__first_name__icontains=search)
            | Q(contact__last_name__icontains=search)
        )
    return qs


def get_asset(*, asset_id: uuid.UUID | str) -> Asset | None:
    return list_assets().filter(id=asset_id).first()


# ---------------------------------------------------------------------------
# AMC plans (Services -> AMC Plans, 2026-12-04)
# ---------------------------------------------------------------------------


def list_amc_plans(
    *,
    search: str = "",
    customer_id: uuid.UUID | str | None = None,
    asset_id: uuid.UUID | str | None = None,
) -> QuerySet[AmcPlan]:
    """
    Services -> AMC Plans: every plan the person may see (both walls are the
    manager's), latest start first, with its customer and assets. `search`
    matches the number, the customer, or an asset's name or serial number.
    Upcoming / Active / Expired is the screen's filter, worked out on each
    record (`state`).
    """
    qs = (
        AmcPlan.objects.select_related("customer", "plan_type")
        .prefetch_related(
            Prefetch("clauses", queryset=AmcPlanClause.all_territories.all()),
            "plan_type__documents",
            Prefetch(
                "plan_assets",
                queryset=AmcPlanAsset.all_territories.select_related("asset__item"),
            ),
        )
        .order_by("-start_date", "-created_at")
    )
    if customer_id:
        qs = qs.filter(customer_id=customer_id)
    if asset_id:
        qs = qs.filter(plan_assets__asset_id=asset_id)
    if search:
        qs = qs.filter(
            Q(amc_no__icontains=search)
            | Q(customer__name__icontains=search)
            | Q(plan_assets__asset__name__icontains=search)
            | Q(plan_assets__asset__serial_number__icontains=search)
        ).distinct()
    return qs


def get_amc_plan(*, plan_id: uuid.UUID | str) -> AmcPlan | None:
    return list_amc_plans().filter(id=plan_id).first()


def asset_amc(asset: Asset, today=None) -> dict | None:
    """
    IS THIS ASSET UNDER AMC (the owner, 2026-12-04): the live plan covering it
    today, else the next one to start; None when neither (no plan, or only
    expired / cancelled ones). Its type and period (the contract only, the split
    of 2026-12-07 -- how often and the next visit come back with Scheduled
    Maintenance); `plan_id` / `amc_no` are the plan's -- the serializer hides them for
    a plan the person may not see. Reads `list_assets()`'s prefetch when there.
    """
    today = today or quote_today()
    links = getattr(asset, "live_amc_links", None)
    if links is None:
        links = list(
            AmcPlanAsset.all_territories.filter(
                asset=asset, plan__status=AmcPlanStatus.ACTIVE
            ).select_related("plan__plan_type")
        )
    plans = [link.plan for link in links if link.plan.end_date >= today]
    if not plans:
        return None
    current = [plan for plan in plans if plan.start_date <= today]
    plan = current[0] if current else min(plans, key=lambda p: p.start_date)
    return {
        "plan_id": str(plan.id),
        "amc_no": plan.amc_no,
        "state": "ACTIVE" if current else "UPCOMING",
        "plan_type": {
            "id": str(plan.plan_type_id),
            "name": plan.plan_type.name,
            "covers_parts": plan.plan_type.covers_parts,
        },
        "start_date": plan.start_date,
        "end_date": plan.end_date,
    }


# ---------------------------------------------------------------------------
# Scheduled Maintenance (Services -> Scheduled Maintenance, 2026-12-07)
# ---------------------------------------------------------------------------


def list_maintenance_schedules(
    *,
    search: str = "",
    status: str = "",
    customer_id: uuid.UUID | str | None = None,
    plan_id: uuid.UUID | str | None = None,
    asset_id: uuid.UUID | str | None = None,
) -> QuerySet[MaintenanceSchedule]:
    """
    Services -> Scheduled Maintenance: every schedule the person may see --
    inside the territory wall AND its own owner or creator, or its plan's, is
    them or below them (2026-12-09; seen like its plan since 2026-12-07) --
    newest first, with its plan,
    customer, asset, template lines and the work orders it has made (all of
    them, so its visits can be worked out; the serializer names only those the
    person may see). `status` is Active / Cancelled ("" = all); `search`
    matches the number, the summary, the plan's number, the customer, or the
    asset's name or serial number.
    """
    qs = (
        # Both walls are the manager's: its own people or its plan's (2026-12-09).
        MaintenanceSchedule.objects.all()
        .select_related("plan__customer", "asset__item")
        .prefetch_related(
            Prefetch(
                "items",
                queryset=MaintenanceScheduleItem.all_territories.select_related("product"),
            ),
            Prefetch(
                "work_orders",
                queryset=WorkOrder.all_territories.only(
                    "id", "wo_no", "status", "schedule_id", "scheduled_for"
                ),
            ),
        )
        .order_by("-created_at")
    )
    if status in MaintenanceScheduleStatus.values:
        qs = qs.filter(status=status)
    if customer_id:
        qs = qs.filter(plan__customer_id=customer_id)
    if plan_id:
        qs = qs.filter(plan_id=plan_id)
    if asset_id:
        qs = qs.filter(asset_id=asset_id)
    if search:
        qs = qs.filter(
            Q(sm_no__icontains=search)
            | Q(summary__icontains=search)
            | Q(plan__amc_no__icontains=search)
            | Q(plan__customer__name__icontains=search)
            | Q(asset__name__icontains=search)
            | Q(asset__serial_number__icontains=search)
        )
    return qs


def get_maintenance_schedule(*, schedule_id: uuid.UUID | str) -> MaintenanceSchedule | None:
    return list_maintenance_schedules().filter(id=schedule_id).first()


def maintenance_plan_choices(
    *, search: str = "", customer_id: uuid.UUID | str | None = None
) -> QuerySet[AmcPlan]:
    """
    The schedule form's plan picker: LIVE plans (not cancelled, not yet ended,
    on India's date) the person may see -- the only ones a schedule may be made
    under. CUSTOMER FIRST, as the other forms: `customer_id` narrows it here.
    """
    qs = (
        AmcPlan.objects.filter(status=AmcPlanStatus.ACTIVE, end_date__gte=quote_today())
        .select_related("customer")
        .order_by("-start_date", "-created_at")
    )
    if customer_id:
        qs = qs.filter(customer_id=customer_id)
    if search:
        qs = qs.filter(Q(amc_no__icontains=search) | Q(customer__name__icontains=search))
    return qs[:PICKER_LIMIT]


def maintenance_asset_choices(
    *, search: str = "", plan_id: uuid.UUID | str | None = None
) -> QuerySet[Asset]:
    """
    The schedule form's asset picker: the assets THE PICKED PLAN covers, when
    the person may see that plan; none until a plan is picked.
    """
    if not plan_id or not AmcPlan.objects.filter(id=plan_id).exists():
        return Asset.objects.none()
    qs = (
        Asset.objects.filter(amc_plan_links__plan_id=plan_id)
        .select_related("item", "customer", "contact")
        .order_by("name")
    )
    if search:
        qs = qs.filter(Q(name__icontains=search) | Q(serial_number__icontains=search))
    return qs[:PICKER_LIMIT]



def list_requests(
    *,
    search: str = "",
    status: str = "",
    customer_id: uuid.UUID | str | None = None,
    contact_id: uuid.UUID | str | None = None,
    asset_id: uuid.UUID | str | None = None,
) -> QuerySet[ServiceRequest]:
    """
    Services -> Requests (2026-12-01): every request the person may see (both
    walls are the manager's), newest first, with its customer and assets.
    `status` narrows it ("" = all); `search` matches the number, summary,
    customer, contact, an asset's name or serial number, or the city.
    """
    qs = (
        ServiceRequest.objects.select_related("customer", "contact")
        .prefetch_related("request_assets__asset__item", "work_orders")
        .order_by("-created_at")
    )
    if status in RequestStatus.values:
        qs = qs.filter(status=status)
    if customer_id:
        qs = qs.filter(customer_id=customer_id)
    if contact_id:
        qs = qs.filter(contact_id=contact_id)
    if asset_id:
        qs = qs.filter(request_assets__asset_id=asset_id)
    if search:
        qs = qs.filter(
            Q(request_no__icontains=search)
            | Q(summary__icontains=search)
            | Q(customer__name__icontains=search)
            | Q(contact__first_name__icontains=search)
            | Q(contact__last_name__icontains=search)
            | Q(request_assets__asset__name__icontains=search)
            | Q(request_assets__asset__serial_number__icontains=search)
            | Q(city__icontains=search)
        ).distinct()
    return qs


def get_request(*, request_id: uuid.UUID | str) -> ServiceRequest | None:
    return list_requests().filter(id=request_id).first()


def list_work_orders(
    *,
    search: str = "",
    status: str = "",
    customer_id: uuid.UUID | str | None = None,
    asset_id: uuid.UUID | str | None = None,
    request_id: uuid.UUID | str | None = None,
) -> QuerySet[WorkOrder]:
    """
    Services -> Work Orders (2026-12-02): every work order the person may see
    (`work_orders_in_sight()`), newest first, with its customer, request,
    assets and lines. `status` narrows it ("" = all); `search` matches the
    number, summary, customer, contact, the request's number, an asset's name
    or serial number, or the city.

    Its lines and assets are read with `all_territories`: they are filed with
    it, which may be above the place of a technician seeing it for a visit.
    `request_in_sight`: whether the person may open the request it came from.
    """
    qs = (
        work_orders_in_sight()
        .annotate(
            request_in_sight=Exists(ServiceRequest.objects.filter(pk=OuterRef("request_id")))
        )
        .select_related("customer", "contact", "request")
        .prefetch_related(
            Prefetch(
                "work_order_assets",
                queryset=WorkOrderAsset.all_territories.select_related("asset__item"),
            ),
            Prefetch("items", queryset=WorkOrderItem.all_territories.all()),
        )
        .order_by("-created_at")
    )
    if status in WorkOrderStatus.values:
        qs = qs.filter(status=status)
    if customer_id:
        qs = qs.filter(customer_id=customer_id)
    if asset_id:
        qs = qs.filter(work_order_assets__asset_id=asset_id)
    if request_id:
        qs = qs.filter(request_id=request_id)
    if search:
        qs = qs.filter(
            Q(wo_no__icontains=search)
            | Q(summary__icontains=search)
            | Q(customer__name__icontains=search)
            | Q(contact__first_name__icontains=search)
            | Q(contact__last_name__icontains=search)
            | Q(request__request_no__icontains=search)
            | Q(work_order_assets__asset__name__icontains=search)
            | Q(work_order_assets__asset__serial_number__icontains=search)
            | Q(city__icontains=search)
        ).distinct()
    return qs


def get_work_order(*, work_order_id: uuid.UUID | str) -> WorkOrder | None:
    return list_work_orders().filter(id=work_order_id).first()


# ---------------------------------------------------------------------------
# Service appointments (Services -> Service Appointments, 2026-12-03)
# ---------------------------------------------------------------------------

_OPEN_APPOINTMENT = (AppointmentStatus.SCHEDULED, AppointmentStatus.IN_PROGRESS)
_HOLDING_APPOINTMENT = (*_OPEN_APPOINTMENT, AppointmentStatus.COMPLETED)


def _appointment_rows(appointments: QuerySet[ServiceAppointment]) -> QuerySet[ServiceAppointment]:
    """
    These appointments with all that `AppointmentRecordSerializer` reads. Every
    appointment that is sent to a screen comes through here.

    The work order's lines and assets are read with `all_territories`: the
    appointment is filed at its technician's place, which may sit BELOW the
    work order's, and a branch technician still sees what the visit is for.
    `work_order_in_sight`: whether they may open the work order itself.
    """
    return (
        appointments.annotate(work_order_in_sight=_work_order_seen("work_order_id"))
        .select_related("work_order__customer", "report")
        .prefetch_related(
            Prefetch(
                "lines",
                queryset=ServiceAppointmentLine.all_territories.select_related(
                    "work_order_item"
                ).order_by("created_at"),
            ),
            Prefetch(
                "work_order__work_order_assets",
                queryset=WorkOrderAsset.all_territories.select_related("asset__item"),
            ),
        )
        .order_by("scheduled_date", "start_time", "sa_no")
    )


def list_appointments(
    *,
    search: str = "",
    status: str = "",
    when: str = "",
    work_order_id: uuid.UUID | str | None = None,
    technician_user_id: uuid.UUID | str | None = None,
) -> QuerySet[ServiceAppointment]:
    """
    Services -> Service Appointments (2026-12-03): every appointment the person
    may see (both walls are the manager's: theirs, their technician's, below
    them), in date and time order. `when`: "today", "upcoming" (after today,
    still open) or "overdue" (before today, still open); `status` narrows it.
    `search` matches the number, the work order's number or summary, the
    customer, or the city.
    """
    qs = _appointment_rows(ServiceAppointment.objects.all())
    today = quote_today()
    if when == "today":
        qs = qs.filter(scheduled_date=today)
    elif when == "upcoming":
        qs = qs.filter(scheduled_date__gt=today, status__in=_OPEN_APPOINTMENT)
    elif when == "overdue":
        qs = qs.filter(scheduled_date__lt=today, status__in=_OPEN_APPOINTMENT)
    if status in AppointmentStatus.values:
        qs = qs.filter(status=status)
    if work_order_id:
        qs = qs.filter(work_order_id=work_order_id)
    if technician_user_id:
        qs = qs.filter(technician_user_id=technician_user_id)
    if search:
        qs = qs.filter(
            Q(sa_no__icontains=search)
            | Q(work_order__wo_no__icontains=search)
            | Q(work_order__summary__icontains=search)
            | Q(work_order__customer__name__icontains=search)
            | Q(work_order__city__icontains=search)
        )
    return qs


def get_appointment(*, appointment_id: uuid.UUID | str) -> ServiceAppointment | None:
    return list_appointments().filter(id=appointment_id).first()


def saved_appointment(appointment: ServiceAppointment) -> ServiceAppointment:
    """
    THE ONE SOMEBODY HAS JUST SAVED, to answer them with -- even when it is now
    out of their sight, filed at the place of a technician working elsewhere.
    Only for that answer: it reads past both walls.
    """
    return _appointment_rows(ServiceAppointment.all_territories.filter(id=appointment.id)).get()


def appointment_work_order_choices(
    *, search: str = "", work_order_id: uuid.UUID | str | None = None
) -> QuerySet[WorkOrder]:
    """
    The appointment form's work orders: OPEN ones the person may see, newest
    first. `work_order_id` asks for that one alone -- a work order panel's
    "Schedule appointment" pre-picks it however many open ones there are (the
    plain list stops at `PICKER_LIMIT`). An id that is no id at all is nothing.
    """
    qs = (
        WorkOrder.objects.filter(status__in=(WorkOrderStatus.NEW, WorkOrderStatus.IN_PROGRESS))
        .select_related("customer")
        .order_by("-created_at")
    )
    if work_order_id:
        try:
            work_order_id = uuid.UUID(str(work_order_id))
        except ValueError:
            return qs.none()
        qs = qs.filter(id=work_order_id)
    if search:
        qs = qs.filter(
            Q(wo_no__icontains=search)
            | Q(summary__icontains=search)
            | Q(customer__name__icontains=search)
        )
    return qs[:PICKER_LIMIT]


def appointment_service_choices(
    *, work_order: WorkOrder, appointment_id: uuid.UUID | str | None = None
) -> list[dict]:
    """
    The work order's SERVICE lines, each with the appointment that holds it
    (`booked_on`, None when free) -- the appointment being edited does not
    count. Parts are never offered.
    """
    holders = (
        ServiceAppointmentLine.all_territories.filter(
            work_order_item__work_order=work_order,
            appointment__status__in=_HOLDING_APPOINTMENT,
        )
        .exclude(appointment_id=appointment_id)
        .select_related("appointment")
    )
    booked = {link.work_order_item_id: link.appointment for link in holders}
    choices = []
    for line in WorkOrderItem.all_territories.filter(
        work_order=work_order, line_type=WorkOrderLineType.SERVICE
    ).order_by("created_at"):
        holder = booked.get(line.id)
        choices.append(
            {
                "id": str(line.id),
                "item_name": line.item_name,
                "description": line.description,
                "quantity": line.quantity,
                "unit": line.unit,
                "booked_on": (
                    {"id": str(holder.id), "sa_no": holder.sa_no, "status": holder.status}
                    if holder
                    else None
                ),
            }
        )
    return choices


def work_order_item_choices(*, search: str = "", fits=None) -> QuerySet[ProductCatalog]:
    """
    The work order's services & parts picker: active items with Sales
    information on (the quote's rule), that the person may see -- and, given
    `fits` (R3, a record's territory), only those that fit it.
    """
    qs = ProductCatalog.objects.filter(is_active=True, is_sellable=True).order_by("name")
    if fits is not None:
        qs = qs.filter(fits)
    if search:
        qs = qs.filter(Q(name__icontains=search) | Q(item_code__icontains=search))
    return qs[:PICKER_LIMIT]


def request_asset_choices(
    *, search: str = "", customer_id: uuid.UUID | str | None = None
) -> QuerySet[Asset]:
    """
    The request and work order forms' asset picker: ACTIVE assets the person
    may see, with whose they are and where they stand. CUSTOMER FIRST (the
    owner, 2026-12-03): the forms pick the customer, then ask for THAT
    customer's machines only (`customer_id`), filtered here rather than on
    the screen so nothing is lost to the picker's limit.
    """
    qs = (
        Asset.objects.filter(status=AssetStatus.ACTIVE)
        .select_related("item", "customer", "contact")
        .order_by("name")
    )
    if customer_id:
        qs = qs.filter(customer_id=customer_id)
    if search:
        qs = qs.filter(
            Q(name__icontains=search)
            | Q(serial_number__icontains=search)
            | Q(customer__name__icontains=search)
            | Q(contact__first_name__icontains=search)
            | Q(contact__last_name__icontains=search)
        )
    return qs[:PICKER_LIMIT]


def asset_item_choices(*, search: str = "", fits=None) -> QuerySet[ProductCatalog]:
    """
    What an asset may be: the active GOODS items the person may see -- and,
    given `fits` (R3, the asset's territory), only those that fit it.
    """
    qs = ProductCatalog.objects.filter(item_type=ItemType.GOODS, is_active=True).order_by("name")
    if fits is not None:
        qs = qs.filter(fits)
    if search:
        qs = qs.filter(Q(name__icontains=search) | Q(item_code__icontains=search))
    return qs[:PICKER_LIMIT]


def asset_customer_choices(*, search: str = "") -> QuerySet[Customer]:
    """The customers the person may see, for the asset form's customer picker."""
    qs = Customer.objects.order_by("name")
    if search:
        qs = qs.filter(name__icontains=search)
    return qs[:PICKER_LIMIT]


def asset_contact_choices(*, search: str = "") -> QuerySet[Contact]:
    """
    The contact persons of every customer the person may see (a contact person
    is seen with its customer), each with its customer, for the contact picker.
    """
    qs = (
        Contact.objects.select_related("customer")
        .filter(customer__in=Customer.objects.all())
        .order_by("first_name", "last_name")
    )
    if search:
        qs = qs.filter(
            Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(customer__name__icontains=search)
        )
    return qs[:PICKER_LIMIT]


# ---------------------------------------------------------------------------
# Service reports (Services -> Service Reports, 2026-12-08)
# ---------------------------------------------------------------------------


def _uuid_or_none(value) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value)) if value else None
    except ValueError:
        return None


def list_appointment_reports(
    *,
    search: str = "",
    status: str = "",
    appointment_id: uuid.UUID | str | None = None,
    work_order_id: uuid.UUID | str | None = None,
) -> QuerySet:
    """
    Services -> Service Reports (2026-12-08): the reports the person may see --
    a report is seen like its appointment (it lives where the appointment
    lives) -- newest first, with the visit, its lines and photos. `status`
    narrows (Draft / Signed); `appointment_id` / `work_order_id` ask for one
    visit's or one job's; `search` matches the number, the appointment's, the
    work order's, or the customer. An id that is no id at all is nothing.
    """
    from products.sms.site_services.models import (
        AppointmentReport,
        AppointmentReportItem,
        AppointmentReportPhoto,
        ReportState,
    )

    qs = (
        AppointmentReport.objects.annotate(
            work_order_in_sight=_work_order_seen("appointment__work_order_id")
        )
        .select_related("appointment__work_order__customer")
        .prefetch_related(
            Prefetch(
                "items",
                queryset=AppointmentReportItem.all_territories.order_by("position", "created_at"),
            ),
            Prefetch(
                "photos", queryset=AppointmentReportPhoto.all_territories.order_by("created_at")
            ),
            Prefetch(
                "appointment__work_order__work_order_assets",
                queryset=WorkOrderAsset.all_territories.select_related("asset__item"),
            ),
        )
        .order_by("-created_at")
    )
    if status in ReportState.values:
        qs = qs.filter(status=status)
    narrowing = (("appointment_id", appointment_id), ("appointment__work_order_id", work_order_id))
    for field, value in narrowing:
        if value:
            wanted = _uuid_or_none(value)
            if wanted is None:
                return qs.none()
            qs = qs.filter(**{field: wanted})
    if search:
        qs = qs.filter(
            Q(sr_no__icontains=search)
            | Q(appointment__sa_no__icontains=search)
            | Q(appointment__work_order__wo_no__icontains=search)
            | Q(appointment__work_order__customer__name__icontains=search)
        )
    return qs


def get_appointment_report(*, report_id: uuid.UUID | str):
    wanted = _uuid_or_none(report_id)
    if wanted is None:
        return None
    return list_appointment_reports().filter(id=wanted).first()
