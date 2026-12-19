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

from django.db.models import Max, Prefetch, Q, QuerySet

from products.dms.sales.models import (
    ConfirmedSite,
    Contact,
    Customer,
    EnquiryStatus,
    ItemType,
    ProductCatalog,
    quote_today,
)
from shared.base_models import (
    NOT_SET,
    TerritoryScopeMissingError,
    allowed_territories,
    item_place,
)

from .exceptions import not_found
from .models import (
    AmcPlan,
    AmcPlanAsset,
    AmcPlanClause,
    AmcPlanStatus,
    AmcPlanType,
    AppointmentStatus,
    Asset,
    AssetStatus,
    Complaint,
    MaintenanceSchedule,
    MaintenanceScheduleItem,
    MaintenanceScheduleStatus,
    RequestStatus,
    ServiceAppointment,
    ServiceAppointmentLine,
    ServiceReport,
    ServiceRequest,
    ServiceSchedule,
    WaterReport,
    WorkOrder,
    WorkOrderAsset,
    WorkOrderItem,
    WorkOrderLineType,
    WorkOrderStatus,
    amc_types_fitting_q,
)

# ---------------------------------------------------------------------------
# Assets (Services -> Assets, 2026-12-01)
# ---------------------------------------------------------------------------

#: How many rows a picker sends: enough to choose from, never the whole table.
PICKER_LIMIT = 50


def list_assets(
    *,
    search: str = "",
    status: str = "",
    item_id: uuid.UUID | str | None = None,
    customer_id: uuid.UUID | str | None = None,
    contact_id: uuid.UUID | str | None = None,
) -> QuerySet[Asset]:
    """
    Every asset the person may see (both walls are the manager's), by name.
    `status` ACTIVE / INACTIVE narrows it ("" = all); `search` matches the name,
    serial number, item, customer or contact.
    """
    qs = (
        Asset.objects.select_related("item", "customer", "contact")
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
# AMC types (DMS settings -> Masters -> AMC Types, 2026-12-07)
# ---------------------------------------------------------------------------


def list_amc_types(*, fits: Q | None, active_only: bool = False) -> QuerySet[AmcPlanType]:
    """
    The AMC types that match `fits` (`amc_types_fitting_q()`; None: all of
    them), by name, with their clauses and documents and how many plans are on
    each (`plan_count`, every territory's -- a count, not the plans).

    `fits` IS SAID BY THE CALLER, never taken from the request's area: ticks do
    not widen types, and a shared one is seen outside its territory -- both of
    which the territory manager would get wrong.
    """
    from django.db.models import Count

    qs = AmcPlanType.all_territories.prefetch_related("clauses", "documents").annotate(
        plan_count=Count("plans", distinct=True)
    )
    if fits is not None:
        qs = qs.filter(fits)
    if active_only:
        qs = qs.filter(is_active=True)
    return qs.order_by("name", "created_at")


def visible_amc_types_q() -> Q | None:
    """The types the person asking sees (R4): the owner (or a script) all of them."""
    place = item_place.get()
    if place is NOT_SET:
        if allowed_territories.get() is None:
            return None
        raise TerritoryScopeMissingError(
            "AMC types were read with no work place decided (item_scope)."
        )
    if place is None or place.sees_everything:
        return None
    return amc_types_fitting_q(place.territory_id, place.root_id)


def get_amc_type(*, type_id: uuid.UUID | str) -> AmcPlanType | None:
    return list_amc_types(fits=visible_amc_types_q()).filter(id=type_id).first()


def root_above(territory_id) -> uuid.UUID | None:
    """The root of the organisation this territory is in."""
    from core.organizations.models import Territory
    from core.organizations.selectors import root_id_of

    place = Territory.objects.select_related("organization").filter(id=territory_id).first()
    return root_id_of(place.organization) if place else None


def amc_types_at(territory_id: uuid.UUID) -> Q:
    """The types an AMC plan filed at this territory may be on."""
    return amc_types_fitting_q(territory_id, root_above(territory_id))


def amc_type_choices(*, territory_id: uuid.UUID | None) -> QuerySet[AmcPlanType]:
    """
    The AMC plan form's types: ACTIVE ones that fit the plan's territory (R4).
    No territory (a person with nowhere to file): none.
    """
    if territory_id is None:
        return AmcPlanType.all_territories.none()
    return list_amc_types(fits=amc_types_at(territory_id), active_only=True)


def amc_type_homes(
    *, organization, app: str, allowed: frozenset[uuid.UUID] | None
) -> list:
    """
    Where this person may file a new AMC type: the open territories running the
    app, of the kinds a type may live at (`AmcPlanType.home_kinds`), in tree
    order (New AMC Type's Territory field) -- the owner's to choose from;
    anybody else's `allowed` is the one place they work at (R4).
    """
    from core.organizations.models import UnitStatus
    from core.organizations.selectors import territories_running

    places = (
        territories_running(organization, app)
        .filter(kind__in=AmcPlanType.home_kinds)
        .exclude(status=UnitStatus.DISABLED)
        .select_related("organization")
    )
    if allowed is not None:
        places = places.filter(id__in=allowed)
    return list(places.order_by("path"))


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
    (both walls are the manager's), newest first, with its customer, request,
    assets and lines. `status` narrows it ("" = all); `search` matches the
    number, summary, customer, contact, the request's number, an asset's name
    or serial number, or the city.
    """
    qs = (
        WorkOrder.objects.select_related("customer", "contact", "request")
        .prefetch_related("work_order_assets__asset__item", "items")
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

    The work order's lines and assets are read with `all_territories`: the
    appointment is filed at its technician's place, which may sit BELOW the
    work order's, and a branch technician still sees what the visit is for.
    """
    qs = (
        ServiceAppointment.objects.select_related("work_order__customer", "report")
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


def list_sites() -> QuerySet[ConfirmedSite]:
    return ConfirmedSite.objects.filter(
        is_active=True,
        # Made by a confirmed sales order (2026-11-28): its enquiry is Closed.
        enquiry__status=EnquiryStatus.CLOSED,
    ).select_related(
        # Its customer is its enquiry's (Sales 2026-11-27: the order links only that).
        "service_profile", "enquiry__customer"
    ).prefetch_related(
        # Its enquiry's quotes; booking visits reads `confirmed_amc_quotes()`.
        "enquiry__quotations",
        # AMC renewals on the site come from other enquiries (`site_quotes`).
        "sales_orders__quotation",
    ).annotate(
        # The last visit actually done, from signed service reports --- the
        # Deployed Sites table counts the next service date from it.
        last_service_report_date=Max("service_reports__service_date"),
    ).order_by("-created_at")


def get_site(site_id: uuid.UUID) -> ConfirmedSite:
    site = list_sites().filter(id=site_id).first()
    if not site:
        raise not_found("Site")
    return site


def list_schedules(
    site_id: uuid.UUID | None = None,
    *,
    technician_user_id: uuid.UUID | None = None,
) -> QuerySet[ServiceSchedule]:
    """
    Visits, earliest first. `technician_user_id` narrows to one person's own
    visits -- the "My visits" view for somebody who does not manage visits.
    Dealer isolation already applies through TerritoryScopedModel.
    """
    qs = ServiceSchedule.objects.select_related("service_report").order_by(
        "scheduled_date", "scheduled_time"
    )
    if site_id:
        qs = qs.filter(site_id=site_id)
    if technician_user_id is not None:
        qs = qs.filter(technician_user_id=technician_user_id)
    return qs


def get_schedule(schedule_id: uuid.UUID) -> ServiceSchedule:
    schedule = ServiceSchedule.objects.filter(id=schedule_id).first()
    if not schedule:
        raise not_found("Service Schedule")
    return schedule


def list_service_reports(site_id: uuid.UUID | None = None) -> QuerySet[ServiceReport]:
    qs = ServiceReport.objects.prefetch_related("attachments").order_by("-service_date")
    if site_id:
        qs = qs.filter(site_id=site_id)
    return qs


def get_service_report(report_id: uuid.UUID) -> ServiceReport:
    report = ServiceReport.objects.filter(id=report_id).prefetch_related("attachments").first()
    if not report:
        raise not_found("Service Report")
    return report


def list_water_reports(site_id: uuid.UUID | None = None) -> QuerySet[WaterReport]:
    qs = WaterReport.objects.all().order_by("-date_tested")
    if site_id:
        qs = qs.filter(site_id=site_id)
    return qs


def get_water_report(report_id: uuid.UUID) -> WaterReport:
    report = WaterReport.objects.filter(id=report_id).first()
    if not report:
        raise not_found("Water Report")
    return report


def list_complaints(
    site_id: uuid.UUID | None = None,
    *,
    only_for_user_id: uuid.UUID | None = None,
) -> QuerySet[Complaint]:
    """
    Complaints, newest first. `only_for_user_id` narrows to the ones that
    person is handling or raised -- the view for somebody who does not manage
    complaints. Dealer isolation already applies through TerritoryScopedModel.
    """
    qs = Complaint.objects.all().order_by("-created_at")
    if site_id:
        qs = qs.filter(site_id=site_id)
    if only_for_user_id is not None:
        qs = qs.filter(
            Q(assigned_service_person_user_id=only_for_user_id)
            | Q(complainant_user_id=only_for_user_id)
        )
    return qs


def get_complaint(complaint_id: uuid.UUID) -> Complaint:
    complaint = Complaint.objects.filter(id=complaint_id).first()
    if not complaint:
        raise not_found("Complaint")
    return complaint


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
    from .models import (
        AppointmentReport,
        AppointmentReportItem,
        AppointmentReportPhoto,
        ReportState,
    )

    qs = (
        AppointmentReport.objects.select_related("appointment__work_order__customer")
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
