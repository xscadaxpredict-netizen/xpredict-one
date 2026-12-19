"""
Write logic for Site Services.
"""

from __future__ import annotations

import base64
import calendar
import datetime
import logging
import random
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from django.core.files.base import ContentFile
from django.utils import timezone

from config.transactions import tenant_atomic
from core.organizations.selectors import (
    dms_people_for_territory,
    dms_people_seeing_territory,
    dms_place_within,
)
from products.dms.amc_types import amc_type_for_record, root_above
from products.dms.numbering import next_number
from products.dms.owners import OWNER_FIELD, set_owner
from products.dms.sales.models import (
    ConfirmedSite,
    Contact,
    Customer,
    ItemType,
    ProductCatalog,
    quote_today,
)
from products.dms.sales.selectors import confirmed_amc_quotes
from products.dms.sales.services import amc_type_use, assert_item_fits, assert_lines_fit
from shared.base_models import (
    NOT_SET,
    ItemPlace,
    closed_territories,
    item_place,
    people_scope,
    territory_scope,
    visible_people,
)
from shared.exceptions import (
    AuthorizationError,
    ConflictError,
    DomainError,
    FieldError,
    InvalidInputError,
)

from .exceptions import AssetSerialTakenError, not_found
from .models import (
    AMC_FREQUENCY_MONTHS,
    ASSET_ADDRESS_PARTS,
    AmcFrequency,
    AmcPlan,
    AmcPlanAsset,
    AmcPlanClause,
    AmcPlanStatus,
    AmcPlanType,
    AmcPlanTypeClause,
    AmcPlanTypeDocument,
    AmcTenure,
    AppointmentReport,
    AppointmentReportItem,
    AppointmentReportPhoto,
    AppointmentStatus,
    Asset,
    AssetStatus,
    Complaint,
    ComplaintStatus,
    MaintenanceSchedule,
    MaintenanceScheduleItem,
    MaintenanceScheduleStatus,
    PreferredTime,
    RaisedVia,
    ReportAttachment,
    ReportState,
    ReportStatus,
    RequestAsset,
    RequestPriority,
    RequestStatus,
    RequestType,
    ScheduleStatus,
    ServiceAppointment,
    ServiceAppointmentLine,
    ServiceReport,
    ServiceRequest,
    ServiceSchedule,
    SignedVia,
    SiteServiceProfile,
    WaterReport,
    WorkOrder,
    WorkOrderAsset,
    WorkOrderItem,
    WorkOrderLineType,
    WorkOrderStatus,
)

logger = logging.getLogger(__name__)


def _decode_base64_signature(b64_string: str, name_prefix: str) -> ContentFile | None:
    """Helper to decode base64 signature strings from SignaturePad into Django ContentFile."""
    if not b64_string or not b64_string.startswith("data:image/"):
        return None

    try:
        format_str, img_str = b64_string.split(';base64,')
        ext = format_str.split('/')[-1]
        data = base64.b64decode(img_str)
        return ContentFile(data, name=f"{name_prefix}_{uuid.uuid4().hex[:8]}.{ext}")
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Assets (Services, 2026-12-01): one installed machine each
# ---------------------------------------------------------------------------

#: What New / Edit Asset may set besides the item, the customer and the address.
ASSET_TEXT_FIELDS = ("name", "notes")
ASSET_DATE_FIELDS = ("installed_on", "warranty_expires_on")


def _get_asset(asset_id: uuid.UUID | str) -> Asset:
    """An asset the person may see; another territory's or a colleague's is not found."""
    asset = Asset.objects.filter(id=asset_id).first()
    if asset is None:
        raise not_found("Asset")
    return asset


def _asset_item(item_id: uuid.UUID | str | None, territory_id) -> ProductCatalog:
    """
    The item an asset is a copy of: required, a GOODS item, still active -- and
    one that fits the asset's territory (R3).
    """
    if not item_id:
        raise InvalidInputError(message="Choose the item this asset is.")
    item = ProductCatalog.objects.filter(id=item_id).first()
    if item is None:
        raise not_found("Item")
    assert_item_fits(item, territory_id)
    if item.item_type != ItemType.GOODS:
        raise InvalidInputError(
            message=f"{item.name} is a service. An asset is a machine: choose a goods item."
        )
    if not item.is_active:
        raise InvalidInputError(message=f"{item.name} is inactive. Choose an active item.")
    return item


def _asset_party(
    customer_id: uuid.UUID | str | None,
    contact_id: uuid.UUID | str | None,
    *,
    missing: str = "Choose the customer this asset belongs to.",
) -> tuple[Customer, Contact | None]:
    """
    A CUSTOMER, AND MAYBE ONE OF ITS CONTACT PERSONS (the owner, 2026-12-01):
    the customer is required; a contact person picked alone brings its
    customer; with both, the person must be that customer's. A contact person
    is seen with its customer. Assets and requests share it.
    """
    customer = None
    if customer_id:
        customer = Customer.objects.filter(id=customer_id).first()
        if customer is None:
            raise not_found("Customer")
    contact = None
    if contact_id:
        contact = (
            Contact.objects.select_related("customer")
            .filter(id=contact_id, customer__in=Customer.objects.all())
            .first()
        )
        if contact is None:
            raise not_found("Contact")
    if customer is None and contact is not None:
        customer = contact.customer
    if customer is None:
        raise InvalidInputError(message=missing)
    if contact is not None and contact.customer_id != customer.id:
        raise InvalidInputError(
            message=f"{contact.name} is not a contact person of {customer.name}.",
        )
    return customer, contact


def _asset_serial(serial_number: str | None, *, except_id: uuid.UUID | None = None) -> str | None:
    """
    Optional, unique in the organisation when given (any case). `all_territories`
    ON PURPOSE: the clash is with every asset, including one the person cannot
    see -- otherwise the database's unique index answers instead.
    """
    serial = (serial_number or "").strip() or None
    if serial is None:
        return None
    clash = Asset.all_territories.filter(serial_number__iexact=serial)
    if except_id:
        clash = clash.exclude(id=except_id)
    if clash.exists():
        raise AssetSerialTakenError(serial)
    return serial


def _assert_asset_dates(asset: Asset) -> None:
    if (
        asset.installed_on
        and asset.warranty_expires_on
        and asset.warranty_expires_on < asset.installed_on
    ):
        raise InvalidInputError(message="The warranty cannot end before the asset was installed.")


def _set_asset_fields(asset: Asset, fields: dict) -> None:
    """Name, notes, dates, status and address parts, as given; other keys are ignored."""
    for key in ASSET_TEXT_FIELDS + ASSET_ADDRESS_PARTS:
        if key in fields:
            setattr(asset, key, (fields[key] or "").strip())
    for key in ASSET_DATE_FIELDS:
        if key in fields:
            setattr(asset, key, fields[key] or None)
    if "status" in fields:
        if fields["status"] not in AssetStatus.values:
            raise InvalidInputError(message="An asset is Active or Inactive.")
        asset.status = fields["status"]
    if not asset.name:
        raise InvalidInputError(message="An asset needs a name.")
    _assert_asset_dates(asset)


@tenant_atomic
def create_asset(
    *,
    territory_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    item_id: uuid.UUID | str | None,
    customer_id: uuid.UUID | str | None = None,
    contact_id: uuid.UUID | str | None = None,
    serial_number: str | None = None,
    **fields,
) -> Asset:
    """
    New Asset. With no address given, it takes the customer's SHIPPING address
    (the machine is usually where the goods were shipped); the screen shows
    that address filled in, so the person can change it before saving.
    """
    owner = fields.pop(OWNER_FIELD, None)
    customer, contact = _asset_party(customer_id, contact_id)
    asset = Asset(
        territory_id=territory_id,
        item=_asset_item(item_id, territory_id),
        customer=customer,
        contact=contact,
        serial_number=_asset_serial(serial_number),
        created_by_user_id=actor_user_id,
    )
    address_given = any((fields.get(part) or "").strip() for part in ASSET_ADDRESS_PARTS)
    if customer is not None and not address_given:
        for part in ASSET_ADDRESS_PARTS:
            setattr(asset, part, getattr(customer, f"shipping_{part}"))
    _set_asset_fields(asset, fields)
    set_owner(asset, owner)
    asset.save()
    return asset


@tenant_atomic
def update_asset(*, asset_id: uuid.UUID, actor_user_id: uuid.UUID, **fields) -> Asset:
    """
    Edit an asset. Only the keys given change; `customer_id` / `contact_id`
    given together or alone re-check the customer rule against what stays.
    """
    owner = fields.pop(OWNER_FIELD, None)
    asset = _get_asset(asset_id)
    if "item_id" in fields:
        item_id = fields.pop("item_id")
        if str(item_id) != str(asset.item_id):
            asset.item = _asset_item(item_id, asset.territory_id)
    if "customer_id" in fields or "contact_id" in fields:
        asset.customer, asset.contact = _asset_party(
            fields.pop("customer_id", asset.customer_id),
            fields.pop("contact_id", asset.contact_id),
        )
    if "serial_number" in fields:
        asset.serial_number = _asset_serial(fields.pop("serial_number"), except_id=asset.id)
    _set_asset_fields(asset, fields)
    asset.updated_by_user_id = actor_user_id
    set_owner(asset, owner)
    asset.save()
    return asset


@tenant_atomic
def delete_asset(*, asset_id: uuid.UUID) -> None:
    """
    Delete an asset. Refused while a request names it (`RequestAsset` is
    PROTECT): refused by name here, never a bare ProtectedError. Visits and
    plans will refuse it too when they exist.
    """
    asset = _get_asset(asset_id)
    if asset.request_links(manager="all_territories").exists():
        raise ConflictError(
            code="asset_on_requests",
            message=f"A request names {asset.name}, so the asset cannot be deleted. "
            "Mark it inactive instead.",
        )
    if asset.work_order_links(manager="all_territories").exists():
        raise ConflictError(
            code="asset_on_work_orders",
            message=f"A work order names {asset.name}, so the asset cannot be deleted. "
            "Mark it inactive instead.",
        )
    if asset.amc_plan_links(manager="all_territories").exists():
        raise ConflictError(
            code="asset_on_amc_plans",
            message=f"An AMC plan covers {asset.name}, so the asset cannot be deleted. "
            "Mark it inactive instead.",
        )
    asset.delete()


# ---------------------------------------------------------------------------
# Requests (Services, 2026-12-01): a customer's ask for service
# ---------------------------------------------------------------------------

#: What New / Edit Request may set besides the customer, the assets and the address.
REQUEST_TEXT_FIELDS = ("summary", "description")
REQUEST_DATE_FIELDS = ("due_date", "preferred_date")
REQUEST_CHOICE_FIELDS = {
    "request_type": RequestType,
    "priority": RequestPriority,
    "raised_via": RaisedVia,
    "preferred_time": PreferredTime,
}

#: THE MOVES A PERSON MAKES (the owner, 2026-12-01; amended 2026-12-04). They
#: are only for a request with NO live work order (one that has it follows it).
#: NOBODY STARTS A REQUEST BY HAND (2026-12-04): it becomes In Progress when it
#: is converted to a work order. By hand it is Completed (solved without a visit,
#: e.g. on the phone) or Cancelled, straight from New. Taking one back: Completed
#: -> New (it was not fixed after all), Cancelled -> New (the customer asked
#: again). In Progress keeps its moves for a request already there without one.
REQUEST_MOVES: dict[str, frozenset[str]] = {
    RequestStatus.NEW: frozenset({RequestStatus.COMPLETED, RequestStatus.CANCELLED}),
    RequestStatus.IN_PROGRESS: frozenset({RequestStatus.COMPLETED, RequestStatus.CANCELLED}),
    RequestStatus.COMPLETED: frozenset({RequestStatus.NEW}),
    RequestStatus.CANCELLED: frozenset({RequestStatus.NEW}),
}

_OPEN_REQUEST = (RequestStatus.NEW, RequestStatus.IN_PROGRESS)


def _get_request(request_id: uuid.UUID | str) -> ServiceRequest:
    """A request the person may see; another territory's or a colleague's is not found."""
    service_request = ServiceRequest.objects.filter(id=request_id).first()
    if service_request is None:
        raise not_found("Request")
    return service_request


def _request_assets(asset_ids) -> list[Asset]:
    """The assets named, in the order given, each one the person may see and active."""
    assets = []
    for asset_id in dict.fromkeys(str(a) for a in asset_ids or ()):
        asset = Asset.objects.select_related("customer", "contact").filter(id=asset_id).first()
        if asset is None:
            raise not_found("Asset")
        if asset.status != AssetStatus.ACTIVE:
            raise InvalidInputError(message=f"{asset.name} is inactive. Mark it active first.")
        assets.append(asset)
    return assets


def _assert_assets_belong(
    assets: list[Asset], customer: Customer | None, contact: Contact | None
) -> None:
    """
    A REQUEST IS ABOUT ITS OWN CUSTOMER'S MACHINES: each asset is that customer's.
    """
    for asset in assets:
        if asset.customer_id != customer.id:
            raise InvalidInputError(message=f"{asset.name} is not {customer.name}'s asset.")


def _request_party(customer_id, contact_id, assets: list[Asset]):
    """
    The customer: as given; or, when none is given, the first asset's (picking an
    asset fills the customer, the owner's "pick one thing" rule).
    """
    if not customer_id and not contact_id and assets:
        customer_id, contact_id = assets[0].customer_id, assets[0].contact_id
    customer, contact = _asset_party(
        customer_id,
        contact_id,
        missing="Choose the customer who asked, or an asset of theirs.",
    )
    _assert_assets_belong(assets, customer, contact)
    return customer, contact


def _set_request_fields(service_request: ServiceRequest, fields: dict) -> None:
    """Text, dates, choices and address parts, as given; other keys are ignored."""
    for key in REQUEST_TEXT_FIELDS + ASSET_ADDRESS_PARTS:
        if key in fields:
            setattr(service_request, key, (fields[key] or "").strip())
    for key in REQUEST_DATE_FIELDS:
        if key in fields:
            setattr(service_request, key, fields[key] or None)
    for key, choices in REQUEST_CHOICE_FIELDS.items():
        if key in fields:
            if fields[key] not in choices.values:
                raise InvalidInputError(message=f"Unknown {key.replace('_', ' ')}: {fields[key]}.")
            setattr(service_request, key, fields[key])
    if not service_request.summary:
        raise InvalidInputError(message="A request needs a summary.")


#: What a request's / work order's dates are called in messages.
_DATE_WORDS = {"due_date": "due date", "preferred_date": "preferred date"}


def _assert_dates(record, *, before: dict | None) -> None:
    """
    THE DUE AND PREFERRED DATES (the owner, 2026-12-03), for requests and work
    orders alike. The due date is the deadline; the preferred date is when the
    customer would like the visit -- so it is ON OR BEFORE the due date. A date
    set now (`before` None: a new record) or changed now is not in the past
    (India's today); one left as it was is not re-checked, so an old job can
    still be saved. Converting a request copies its dates as they are.
    """
    today = quote_today()
    for name, word in _DATE_WORDS.items():
        value = getattr(record, name)
        changed = before is None or before.get(name) != value
        if value and changed and value < today:
            raise InvalidInputError(message=f"The {word} cannot be in the past.")
    if record.due_date and record.preferred_date and record.preferred_date > record.due_date:
        raise InvalidInputError(message="The preferred date cannot be after the due date.")


def _dates_of(record) -> dict:
    return {name: getattr(record, name) for name in _DATE_WORDS}


def _history_entry(*, actor_user_id, to: str, from_: str | None = None, reason: str = "") -> dict:
    entry = {"at": timezone.now().isoformat(), "by": str(actor_user_id), "to": to}
    if from_:
        entry["from"] = from_
    if reason:
        entry["reason"] = reason
    return entry


def _link_assets(service_request: ServiceRequest, assets: list[Asset], actor_user_id) -> None:
    """The request's assets become exactly `assets`."""
    keep = {asset.id for asset in assets}
    service_request.request_assets.exclude(asset_id__in=keep).delete()
    have = set(service_request.request_assets.values_list("asset_id", flat=True))
    for asset in assets:
        if asset.id not in have:
            RequestAsset.objects.create(
                territory_id=service_request.territory_id,
                request=service_request,
                asset=asset,
                created_by_user_id=actor_user_id,
            )


@tenant_atomic
def create_request(
    *,
    territory_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    customer_id: uuid.UUID | str | None = None,
    contact_id: uuid.UUID | str | None = None,
    asset_ids=(),
    **fields,
) -> ServiceRequest:
    """
    New Request, raised by staff for a customer. With no address given it takes
    the first asset's, else the customer's shipping address.
    """
    owner = fields.pop(OWNER_FIELD, None)
    assets = _request_assets(asset_ids)
    customer, contact = _request_party(customer_id, contact_id, assets)
    service_request = ServiceRequest(
        territory_id=territory_id,
        customer=customer,
        contact=contact,
        created_by_user_id=actor_user_id,
    )
    address_given = any((fields.get(part) or "").strip() for part in ASSET_ADDRESS_PARTS)
    if not address_given:
        if assets:
            source = {part: getattr(assets[0], part) for part in ASSET_ADDRESS_PARTS}
        elif customer is not None:
            source = {part: getattr(customer, f"shipping_{part}") for part in ASSET_ADDRESS_PARTS}
        else:
            source = {}
        for part, value in source.items():
            setattr(service_request, part, value)
    _set_request_fields(service_request, fields)
    _assert_dates(service_request, before=None)
    service_request.request_no = next_number(ServiceRequest, "request_no", "REQ", territory_id)
    service_request.history = [_history_entry(actor_user_id=actor_user_id, to=RequestStatus.NEW)]
    set_owner(service_request, owner)
    service_request.save()
    _link_assets(service_request, assets, actor_user_id)
    return service_request


@tenant_atomic
def update_request(*, request_id: uuid.UUID, actor_user_id: uuid.UUID, **fields) -> ServiceRequest:
    """
    Edit an open request (New or In Progress); a Completed or Cancelled one is
    read only until it is taken back. Only the keys given change; a new
    customer or asset list re-checks that the assets are the customer's.
    """
    owner = fields.pop(OWNER_FIELD, None)
    service_request = _get_request(request_id)
    if service_request.status not in _OPEN_REQUEST:
        raise ConflictError(
            code="request_closed",
            message=f"{service_request.request_no} is {service_request.get_status_display()}. "
            "Take it back to change it.",
        )
    if {"customer_id", "contact_id", "asset_ids"} & fields.keys():
        assets = (
            _request_assets(fields.pop("asset_ids"))
            if "asset_ids" in fields
            else [link.asset for link in service_request.request_assets.select_related("asset")]
        )
        customer, contact = _asset_party(
            fields.pop("customer_id", service_request.customer_id),
            fields.pop("contact_id", service_request.contact_id),
            missing="Choose the customer who asked.",
        )
        _assert_assets_belong(assets, customer, contact)
        service_request.customer, service_request.contact = customer, contact
        _link_assets(service_request, assets, actor_user_id)
    dates_before = _dates_of(service_request)
    _set_request_fields(service_request, fields)
    _assert_dates(service_request, before=dates_before)
    service_request.updated_by_user_id = actor_user_id
    set_owner(service_request, owner)
    service_request.save()
    return service_request


@tenant_atomic
def set_request_status(
    *, request_id: uuid.UUID, actor_user_id: uuid.UUID, status: str, reason: str = ""
) -> ServiceRequest:
    """
    Move a request along `REQUEST_MOVES`. Cancelling needs a reason. Each move
    is written to its history; taking one back clears when it finished.
    """
    service_request = _get_request(request_id)
    current = service_request.status
    # THE REQUEST FOLLOWS ITS WORK ORDER (2026-12-02): move that instead.
    work_order = _live_work_order(service_request)
    if work_order is not None:
        raise ConflictError(
            code="request_has_work_order",
            message=f"{service_request.request_no} follows its work order {work_order.wo_no}. "
            "Move the work order instead.",
        )
    if status == RequestStatus.IN_PROGRESS:
        raise ConflictError(
            code="starts_with_work_order",
            message=f"{service_request.request_no} starts when it is converted to a work order.",
        )
    if status not in REQUEST_MOVES.get(current, frozenset()):
        wanted = RequestStatus(status).label if status in RequestStatus.values else status
        raise ConflictError(
            code="invalid_status_move",
            message=f"{service_request.request_no} is {service_request.get_status_display()}; "
            f"it cannot become {wanted}.",
        )
    reason = (reason or "").strip()
    if status == RequestStatus.CANCELLED and not reason:
        raise InvalidInputError(message="Say why the request is cancelled.")
    now = timezone.now()
    service_request.status = status
    service_request.completed_at = now if status == RequestStatus.COMPLETED else None
    service_request.cancelled_at = now if status == RequestStatus.CANCELLED else None
    service_request.cancel_reason = reason if status == RequestStatus.CANCELLED else ""
    service_request.history = [
        *service_request.history,
        _history_entry(actor_user_id=actor_user_id, to=status, from_=current, reason=reason),
    ]
    service_request.updated_by_user_id = actor_user_id
    service_request.save()
    return service_request


@tenant_atomic
def delete_request(*, request_id: uuid.UUID) -> None:
    """Delete a New request (raised by mistake). Once work has started, cancel it instead."""
    service_request = _get_request(request_id)
    if WorkOrder.all_territories.filter(request=service_request).exists():
        raise ConflictError(
            code="request_has_work_order",
            message=f"{service_request.request_no} has a work order, so it cannot be deleted. "
            "Cancel it instead.",
        )
    if service_request.status != RequestStatus.NEW:
        raise ConflictError(
            code="request_not_new",
            message=f"{service_request.request_no} is {service_request.get_status_display()}. "
            "Cancel it instead of deleting it.",
        )
    service_request.delete()


# ---------------------------------------------------------------------------
# Work orders (Services, 2026-12-02): the job itself
# ---------------------------------------------------------------------------

#: What New / Edit Work Order may set besides the customer, assets, address and lines.
WORK_ORDER_TEXT_FIELDS = ("summary", "description")
WORK_ORDER_DATE_FIELDS = ("due_date", "preferred_date")
WORK_ORDER_CHOICE_FIELDS = {
    "work_type": RequestType,
    "priority": RequestPriority,
    "preferred_time": PreferredTime,
}

#: THE MOVES A PERSON MAKES (the owner, 2026-12-02; amended 2026-12-03). A finished
#: work order can be taken back: Completed -> In Progress, Cancelled -> New.
#: NOBODY STARTS ONE BY HAND (the owner, 2026-12-03): New -> In Progress happens
#: only when its first appointment starts (`set_appointment_status()`). New ->
#: Completed is by hand for a work order with NO services (parts only, no visit
#: possible); one with services is refused by `_assert_appointments_finished()`.
WORK_ORDER_MOVES: dict[str, frozenset[str]] = {
    WorkOrderStatus.NEW: frozenset({WorkOrderStatus.COMPLETED, WorkOrderStatus.CANCELLED}),
    WorkOrderStatus.IN_PROGRESS: frozenset(
        {WorkOrderStatus.COMPLETED, WorkOrderStatus.CANCELLED}
    ),
    WorkOrderStatus.COMPLETED: frozenset({WorkOrderStatus.IN_PROGRESS}),
    WorkOrderStatus.CANCELLED: frozenset({WorkOrderStatus.NEW}),
}

_OPEN_WORK_ORDER = (WorkOrderStatus.NEW, WorkOrderStatus.IN_PROGRESS)

#: What the REQUEST becomes when its work order moves (the request follows it).
_REQUEST_FOLLOWS = {
    WorkOrderStatus.IN_PROGRESS: RequestStatus.IN_PROGRESS,
    WorkOrderStatus.COMPLETED: RequestStatus.COMPLETED,
    WorkOrderStatus.NEW: RequestStatus.IN_PROGRESS,
    WorkOrderStatus.CANCELLED: RequestStatus.NEW,
}


def _get_work_order(work_order_id: uuid.UUID | str) -> WorkOrder:
    """A work order the person may see; another territory's or a colleague's is not found."""
    work_order = WorkOrder.objects.filter(id=work_order_id).first()
    if work_order is None:
        raise not_found("Work order")
    return work_order


def _live_work_order(service_request: ServiceRequest) -> WorkOrder | None:
    """The request's work order that is not cancelled, if any (one at a time)."""
    return (
        WorkOrder.all_territories.filter(request=service_request)
        .exclude(status=WorkOrderStatus.CANCELLED)
        .first()
    )


def _set_work_order_fields(work_order: WorkOrder, fields: dict) -> None:
    """Text, dates, choices and address parts, as given; other keys are ignored."""
    for key in WORK_ORDER_TEXT_FIELDS + ASSET_ADDRESS_PARTS:
        if key in fields:
            setattr(work_order, key, (fields[key] or "").strip())
    for key in WORK_ORDER_DATE_FIELDS:
        if key in fields:
            setattr(work_order, key, fields[key] or None)
    for key, choices in WORK_ORDER_CHOICE_FIELDS.items():
        if key in fields:
            if fields[key] not in choices.values:
                raise InvalidInputError(message=f"Unknown {key.replace('_', ' ')}: {fields[key]}.")
            setattr(work_order, key, fields[key])
    if not work_order.summary:
        raise InvalidInputError(message="A work order needs a summary.")


def _link_work_order_assets(work_order: WorkOrder, assets: list[Asset], actor_user_id) -> None:
    """The work order's assets become exactly `assets`."""
    keep = {asset.id for asset in assets}
    work_order.work_order_assets.exclude(asset_id__in=keep).delete()
    have = set(work_order.work_order_assets.values_list("asset_id", flat=True))
    for asset in assets:
        if asset.id not in have:
            WorkOrderAsset.objects.create(
                work_order=work_order, asset=asset, created_by_user_id=actor_user_id
            )


def _line_type(product: ProductCatalog) -> str:
    """
    SERVICE OR PART (the owner, 2026-12-03): the item decides -- a Service item
    is a Service line, a Goods item a Part. Nothing the screen sends changes it.
    """
    return (
        WorkOrderLineType.SERVICE
        if product.item_type == ItemType.SERVICE
        else WorkOrderLineType.PART
    )


#: An appointment that still holds its services: any but a cancelled one (a
#: completed appointment did them).
_HOLDING_APPOINTMENT = (
    AppointmentStatus.SCHEDULED,
    AppointmentStatus.IN_PROGRESS,
    AppointmentStatus.COMPLETED,
)
_OPEN_APPOINTMENT = (AppointmentStatus.SCHEDULED, AppointmentStatus.IN_PROGRESS)


def _appointment_named(appointment: ServiceAppointment) -> str:
    """
    'appointment SA/...' -- or 'another appointment' when the caller may not
    see it: somebody working on a work order must not learn the numbers of
    visits kept from them (by the territory wall or the people test).
    """
    if ServiceAppointment.objects.filter(pk=appointment.pk).exists():
        return f"appointment {appointment.sa_no}"
    return "another appointment"


def _work_order_named(work_order: WorkOrder) -> str:
    """'work order WO/...' -- or 'another work order' when the caller may not see it (step 2)."""
    if WorkOrder.objects.filter(pk=work_order.pk).exists():
        return f"work order {work_order.wo_no}"
    return "another work order"


def _report_named(report) -> str:
    """'service report SR/...' -- or 'a service report' when the caller may not see it (step 2)."""
    if AppointmentReport.objects.filter(pk=report.pk).exists():
        return f"service report {report.sr_no}"
    return "a service report"


def _holding_appointment(
    line: WorkOrderItem, *, exclude: ServiceAppointment | None = None
) -> ServiceAppointment | None:
    """The appointment that holds this service line, if any (one at a time)."""
    qs = ServiceAppointment.all_territories.filter(
        lines__work_order_item=line, status__in=_HOLDING_APPOINTMENT
    )
    if exclude is not None and exclude.pk:
        qs = qs.exclude(id=exclude.pk)
    return qs.first()


def _write_work_order_items(work_order: WorkOrder, items, actor_user_id) -> None:
    """
    The work order's SERVICES AND PARTS become exactly `items`. EVERY LINE IS AN
    ITEM (the owner, 2026-12-03): one not in the list is added first (the line's
    "+ Add new item"), so no line is typed by hand; the description is an
    optional note. The item's name, base price and whether it is a service or a
    part (`_line_type`) are the server's.

    LINES KEEP WHO THEY ARE (service appointments, 2026-12-03): a line sent with
    its `id` is changed in place, so a service booked on an appointment stays
    booked through an edit. A line left out is removed -- refused while an
    appointment holds it -- and a booked service keeps its item.
    """
    existing = {str(line.id): line for line in WorkOrderItem.all_territories.filter(
        work_order=work_order
    )}
    # R3: an item new to this work order fits its territory; lines keep theirs.
    assert_lines_fit(
        [item.get("product_id") for item in items or ()],
        work_order.territory_id,
        kept={line.product_id for line in existing.values()},
    )
    kept: set[str] = set()
    for index, item in enumerate(items or ()):
        if not item.get("product_id"):
            raise InvalidInputError(
                message=f"Line {index + 1}: pick an item, or add it as a new item."
            )
        # Checked above or already on the work order (R3): read as it is.
        product = ProductCatalog.all_territories.filter(
            id=item["product_id"], is_active=True
        ).first()
        if product is None:
            raise InvalidInputError(
                message=f"Line {index + 1}: that item no longer exists. Pick it again.",
            )
        description = (item.get("description") or "").strip()
        quantity = int(item.get("quantity") or 0)
        if quantity < 1:
            raise InvalidInputError(message=f"Line {index + 1}: the quantity is at least 1.")
        line = existing.get(str(item.get("id") or ""))
        if line is None:
            line = WorkOrderItem(work_order=work_order, created_by_user_id=actor_user_id)
        else:
            kept.add(str(line.id))
            if line.product_id != product.id:
                holder = _holding_appointment(line)
                if holder is not None:
                    raise ConflictError(
                        code="service_booked",
                        message=f"Line {index + 1} ({line.item_name}) is on "
                        f"{_appointment_named(holder)}, so its item cannot change. Take it "
                        "off that appointment first.",
                    )
            line.updated_by_user_id = actor_user_id
        line.product = product
        line.item_name = product.name[:255]
        line.description = description[:500]
        line.hsn_code = (item.get("hsn") or product.hsn_code)[:20]
        line.unit = (item.get("unit") or product.unit)[:20]
        # The catalogue's price, whatever the screen sent.
        line.locked_base_price = product.base_price
        line.locked_margin = Decimal(str(item.get("margin") or 0))
        line.locked_gst_rate = Decimal(
            str(item.get("gst_rate") if item.get("gst_rate") is not None else 18)
        )
        line.quantity = quantity
        line.line_type = _line_type(product)
        line.save()
    for line_id, line in existing.items():
        if line_id in kept:
            continue
        holder = _holding_appointment(line)
        if holder is not None:
            raise ConflictError(
                code="service_booked",
                message=f"{line.item_name} is on {_appointment_named(holder)}. Take it off "
                "that appointment before removing it.",
            )
        # Only cancelled appointments name it now; they let it go.
        ServiceAppointmentLine.all_territories.filter(work_order_item=line).delete()
        line.delete()


def _move_request(service_request: ServiceRequest, to: str, *, actor_user_id, reason: str) -> None:
    """
    THE REQUEST FOLLOWS ITS WORK ORDER (the owner, 2026-12-02): moved by the
    system, outside `REQUEST_MOVES` (a person cannot move a request that has a
    live work order), and written to its history with why.
    """
    current = service_request.status
    if current == to:
        return
    now = timezone.now()
    service_request.status = to
    service_request.completed_at = now if to == RequestStatus.COMPLETED else None
    service_request.cancelled_at = None
    service_request.cancel_reason = ""
    service_request.history = [
        *service_request.history,
        _history_entry(actor_user_id=actor_user_id, to=to, from_=current, reason=reason),
    ]
    service_request.updated_by_user_id = actor_user_id
    service_request.save()


@tenant_atomic
def create_work_order(
    *,
    territory_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    customer_id: uuid.UUID | str | None = None,
    contact_id: uuid.UUID | str | None = None,
    asset_ids=(),
    items=(),
    **fields,
) -> WorkOrder:
    """
    New Work Order, DIRECTLY (no request): for the customer named, or the first
    asset's. With no address given it takes the first asset's, else the
    customer's shipping address.
    """
    owner = fields.pop(OWNER_FIELD, None)
    assets = _request_assets(asset_ids)
    customer, contact = _request_party(customer_id, contact_id, assets)
    work_order = WorkOrder(
        territory_id=territory_id,
        customer=customer,
        contact=contact,
        created_by_user_id=actor_user_id,
    )
    if not any((fields.get(part) or "").strip() for part in ASSET_ADDRESS_PARTS):
        if assets:
            source = {part: getattr(assets[0], part) for part in ASSET_ADDRESS_PARTS}
        else:
            source = {part: getattr(customer, f"shipping_{part}") for part in ASSET_ADDRESS_PARTS}
        for part, value in source.items():
            setattr(work_order, part, value)
    _set_work_order_fields(work_order, fields)
    _assert_dates(work_order, before=None)
    work_order.wo_no = next_number(WorkOrder, "wo_no", "WO", territory_id)
    work_order.history = [_history_entry(actor_user_id=actor_user_id, to=WorkOrderStatus.NEW)]
    set_owner(work_order, owner)
    work_order.save()
    _link_work_order_assets(work_order, assets, actor_user_id)
    _write_work_order_items(work_order, items, actor_user_id)
    return work_order


@tenant_atomic
def convert_request_to_work_order(
    *, request_id: uuid.UUID, actor_user_id: uuid.UUID, items=(), **fields
) -> WorkOrder:
    """
    CONVERT TO WORK ORDER (the owner, 2026-12-02): a New work order copying the
    request -- summary, description, type, priority, customer, contact, assets,
    address and dates -- living where the request lives. Refused for a
    completed or cancelled request, and while the request already has a live
    work order (one at a time). The request becomes In Progress.

    THROUGH THE NEW WORK ORDER FORM (the owner, 2026-12-04): the form opens
    filled in from the request and sends what it holds, so `fields` (the New
    Work Order fields) and `items` (its services & parts) override the copy --
    a key not sent keeps the request's value. THE CUSTOMER IS LOCKED: a
    `customer_id` other than the request's is refused (409 `customer_locked`);
    the contact person and assets may change within that customer. The
    request's own dates are not re-checked; a date changed here is.
    """
    owner = fields.pop(OWNER_FIELD, None)
    service_request = (
        ServiceRequest.objects.select_for_update().filter(id=request_id).first()
    )
    if service_request is None:
        raise not_found("Request")
    if service_request.status not in _OPEN_REQUEST:
        raise ConflictError(
            code="request_closed",
            message=f"{service_request.request_no} is {service_request.get_status_display()}. "
            "Take it back before converting it.",
        )
    existing = _live_work_order(service_request)
    if existing is not None:
        raise ConflictError(
            code="request_has_work_order",
            message=f"{service_request.request_no} already has "
            f"{_work_order_named(existing)}. Cancel that one first.",
        )
    work_order = WorkOrder(
        territory_id=service_request.territory_id,
        request=service_request,
        summary=service_request.summary,
        description=service_request.description,
        work_type=service_request.request_type,
        priority=service_request.priority,
        customer=service_request.customer,
        contact=service_request.contact,
        due_date=service_request.due_date,
        preferred_date=service_request.preferred_date,
        preferred_time=service_request.preferred_time,
        created_by_user_id=actor_user_id,
        **{part: getattr(service_request, part) for part in ASSET_ADDRESS_PARTS},
    )
    if "customer_id" in fields and str(fields.pop("customer_id")) != str(
        service_request.customer_id
    ):
        raise ConflictError(
            code="customer_locked",
            message=f"A work order made from {service_request.request_no} is for its customer, "
            f"{service_request.customer.name}.",
        )
    assets = [link.asset for link in service_request.request_assets.select_related("asset")]
    if {"contact_id", "asset_ids"} & fields.keys():
        if "asset_ids" in fields:
            assets = _request_assets(fields.pop("asset_ids"))
        customer, contact = _asset_party(
            service_request.customer_id,
            fields.pop("contact_id", service_request.contact_id),
            missing="Choose the customer the work order is for.",
        )
        _assert_assets_belong(assets, customer, contact)
        work_order.contact = contact
    dates_before = _dates_of(work_order)
    _set_work_order_fields(work_order, fields)
    _assert_dates(work_order, before=dates_before)
    work_order.wo_no = next_number(WorkOrder, "wo_no", "WO", service_request.territory_id)
    work_order.history = [
        _history_entry(
            actor_user_id=actor_user_id,
            to=WorkOrderStatus.NEW,
            reason=f"Made from request {service_request.request_no}.",
        )
    ]
    set_owner(work_order, owner)
    work_order.save()
    _link_work_order_assets(work_order, assets, actor_user_id)
    _write_work_order_items(work_order, items, actor_user_id)
    _move_request(
        service_request,
        RequestStatus.IN_PROGRESS,
        actor_user_id=actor_user_id,
        reason=f"Work order {work_order.wo_no} made.",
    )
    return work_order


@tenant_atomic
def update_work_order(
    *, work_order_id: uuid.UUID, actor_user_id: uuid.UUID, items=None, **fields
) -> WorkOrder:
    """
    Edit an open work order (New or In Progress); a Completed or Cancelled one
    is read only until it is taken back. Only the keys given change; a new
    customer or asset list re-checks that the assets are the customer's. One
    made from a request keeps the request's customer.
    """
    owner = fields.pop(OWNER_FIELD, None)
    work_order = _get_work_order(work_order_id)
    if work_order.status not in _OPEN_WORK_ORDER:
        raise ConflictError(
            code="work_order_closed",
            message=f"{work_order.wo_no} is {work_order.get_status_display()}. "
            "Take it back to change it.",
        )
    if work_order.request_id is not None and "customer_id" in fields and str(
        fields["customer_id"]
    ) != str(work_order.customer_id):
        raise ConflictError(
            code="customer_locked",
            message=f"{work_order.wo_no} was made from request {work_order.request.request_no}, "
            "so its customer cannot change.",
        )
    if {"customer_id", "contact_id", "asset_ids"} & fields.keys():
        assets = (
            _request_assets(fields.pop("asset_ids"))
            if "asset_ids" in fields
            else [link.asset for link in work_order.work_order_assets.select_related("asset")]
        )
        customer, contact = _asset_party(
            fields.pop("customer_id", work_order.customer_id),
            fields.pop("contact_id", work_order.contact_id),
            missing="Choose the customer the work order is for.",
        )
        _assert_assets_belong(assets, customer, contact)
        work_order.customer, work_order.contact = customer, contact
        _link_work_order_assets(work_order, assets, actor_user_id)
    dates_before = _dates_of(work_order)
    _set_work_order_fields(work_order, fields)
    _assert_dates(work_order, before=dates_before)
    work_order.updated_by_user_id = actor_user_id
    set_owner(work_order, owner)
    work_order.save()
    if items is not None:
        _write_work_order_items(work_order, items, actor_user_id)
    return work_order


@tenant_atomic
def set_work_order_status(
    *, work_order_id: uuid.UUID, actor_user_id: uuid.UUID, status: str, reason: str = ""
) -> WorkOrder:
    """
    Move a work order along `WORK_ORDER_MOVES`, by hand. It is never STARTED by
    hand -- its first appointment starting does that. Cancelling needs a
    reason. Each move is written to its history;
    taking one back clears when it finished. ITS REQUEST FOLLOWS: In Progress
    while worked on, Completed with it, back to New when it is cancelled (and
    In Progress again when it is taken back). Taking a cancelled one back is
    refused while its request has another live work order.
    """
    work_order = _get_work_order(work_order_id)
    current = work_order.status
    if current == WorkOrderStatus.NEW and status == WorkOrderStatus.IN_PROGRESS:
        raise ConflictError(
            code="starts_with_appointment",
            message=f"{work_order.wo_no} starts when its first appointment starts.",
        )
    if status not in WORK_ORDER_MOVES.get(current, frozenset()):
        wanted = WorkOrderStatus(status).label if status in WorkOrderStatus.values else status
        raise ConflictError(
            code="invalid_status_move",
            message=f"{work_order.wo_no} is {work_order.get_status_display()}; "
            f"it cannot become {wanted}.",
        )
    reason = (reason or "").strip()
    if status == WorkOrderStatus.CANCELLED and not reason:
        raise InvalidInputError(message="Say why the work order is cancelled.")
    if status in (WorkOrderStatus.COMPLETED, WorkOrderStatus.CANCELLED):
        _assert_appointments_finished(work_order, completing=status == WorkOrderStatus.COMPLETED)
    return _apply_work_order_move(
        work_order, status, actor_user_id=actor_user_id, reason=reason
    )


def _open_appointment(work_order: WorkOrder) -> ServiceAppointment | None:
    """The work order's first appointment still Scheduled or In Progress, if any."""
    return (
        ServiceAppointment.all_territories.filter(
            work_order=work_order, status__in=_OPEN_APPOINTMENT
        )
        .order_by("scheduled_date", "start_time")
        .first()
    )


def _services_not_done(work_order: WorkOrder) -> list[str]:
    """The work order's SERVICE lines not done on a completed appointment, by name."""
    return [
        line.item_name
        for line in WorkOrderItem.all_territories.filter(
            work_order=work_order, line_type=WorkOrderLineType.SERVICE
        ).exclude(appointment_lines__appointment__status=AppointmentStatus.COMPLETED)
    ]


def _all_services_done(work_order: WorkOrder) -> bool:
    """
    THE JOB IS DONE (the owner, 2026-12-03): it has services, none of its
    appointments is open, and every service was done on a completed appointment.
    """
    has_services = WorkOrderItem.all_territories.filter(
        work_order=work_order, line_type=WorkOrderLineType.SERVICE
    ).exists()
    return (
        has_services
        and _open_appointment(work_order) is None
        and not _services_not_done(work_order)
    )


def _assert_appointments_finished(work_order: WorkOrder, *, completing: bool) -> None:
    """
    By hand, a work order is completed or cancelled only when no appointment
    of it is still Scheduled or In Progress -- and completed only when every
    service on it was done on a completed appointment. A work order with no
    services is not held back. (It also COMPLETES BY ITSELF when its last
    appointment does: `set_appointment_status()`, the owner, 2026-12-03.)
    """
    still_open = _open_appointment(work_order)
    if still_open is not None:
        named = _appointment_named(still_open)
        raise ConflictError(
            code="appointment_open",
            message=f"{named[0].upper()}{named[1:]} is still "
            f"{still_open.get_status_display()}. Complete or cancel it first.",
        )
    if not completing:
        return
    not_done = _services_not_done(work_order)
    if not_done:
        raise ConflictError(
            code="services_not_done",
            message="Not done on an appointment yet: " + ", ".join(not_done) + ".",
        )


def _apply_work_order_move(
    work_order: WorkOrder, status: str, *, actor_user_id: uuid.UUID, reason: str = ""
) -> WorkOrder:
    """
    The move itself, written to the work order's history; ITS REQUEST FOLLOWS.
    Also made by the system: an appointment starting moves a New work order to
    In Progress, whoever may see the work order.
    """
    current = work_order.status
    service_request = None
    if work_order.request_id is not None:
        service_request = ServiceRequest.all_territories.select_for_update().get(
            id=work_order.request_id
        )
        if current == WorkOrderStatus.CANCELLED:
            other = _live_work_order(service_request)
            if other is not None:
                raise ConflictError(
                    code="request_has_work_order",
                    message=f"Request {service_request.request_no} has "
                    f"{_work_order_named(other)} now, so {work_order.wo_no} cannot be "
                    "taken back.",
                )
    now = timezone.now()
    work_order.status = status
    work_order.completed_at = now if status == WorkOrderStatus.COMPLETED else None
    work_order.cancelled_at = now if status == WorkOrderStatus.CANCELLED else None
    work_order.cancel_reason = reason if status == WorkOrderStatus.CANCELLED else ""
    work_order.history = [
        *work_order.history,
        _history_entry(actor_user_id=actor_user_id, to=status, from_=current, reason=reason),
    ]
    work_order.updated_by_user_id = actor_user_id
    work_order.save()
    if service_request is not None:
        _move_request(
            service_request,
            _REQUEST_FOLLOWS[status],
            actor_user_id=actor_user_id,
            reason=f"Work order {work_order.wo_no}: {WorkOrderStatus(status).label}.",
        )
    return work_order


@tenant_atomic
def delete_work_order(*, work_order_id: uuid.UUID, actor_user_id: uuid.UUID) -> None:
    """
    Delete a New work order (made by mistake). Once work has started, cancel it
    instead. One made from a request puts the request back to New.
    """
    work_order = _get_work_order(work_order_id)
    if work_order.status != WorkOrderStatus.NEW:
        raise ConflictError(
            code="work_order_not_new",
            message=f"{work_order.wo_no} is {work_order.get_status_display()}. "
            "Cancel it instead of deleting it.",
        )
    if ServiceAppointment.all_territories.filter(work_order=work_order).exists():
        raise ConflictError(
            code="work_order_has_appointments",
            message=f"{work_order.wo_no} has appointments. Cancel it instead of deleting it.",
        )
    service_request = work_order.request
    wo_no = work_order.wo_no
    work_order.delete()
    if service_request is not None and _live_work_order(service_request) is None:
        _move_request(
            service_request,
            RequestStatus.NEW,
            actor_user_id=actor_user_id,
            reason=f"Work order {wo_no} deleted.",
        )


# ============================================================================
# Service appointments (the owner, 2026-12-03)
# ============================================================================

#: THE ALLOWED MOVES. A finished appointment can be taken back: Completed ->
#: In Progress, Cancelled -> Scheduled (if its services are still free).
APPOINTMENT_MOVES: dict[str, frozenset[str]] = {
    AppointmentStatus.SCHEDULED: frozenset(
        {AppointmentStatus.IN_PROGRESS, AppointmentStatus.CANCELLED}
    ),
    AppointmentStatus.IN_PROGRESS: frozenset(
        {AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED}
    ),
    AppointmentStatus.COMPLETED: frozenset({AppointmentStatus.IN_PROGRESS}),
    AppointmentStatus.CANCELLED: frozenset({AppointmentStatus.SCHEDULED}),
}

_WHEN = ("scheduled_date", "start_time", "end_time")


def _get_appointment(appointment_id: uuid.UUID | str) -> ServiceAppointment:
    """An appointment the person may see (theirs, their technician's, or below them)."""
    appointment = ServiceAppointment.objects.filter(id=appointment_id).first()
    if appointment is None:
        raise not_found("Appointment")
    return appointment


def _lock_work_order(work_order_id) -> WorkOrder:
    """
    The appointment's work order, locked, so two appointments cannot book the
    same service at once. `all_territories`: a branch technician may not see a
    dealer's work order, yet works on its appointment.
    """
    return WorkOrder.all_territories.select_for_update().get(id=work_order_id)


def _assert_work_order_open(work_order: WorkOrder) -> None:
    if work_order.status not in _OPEN_WORK_ORDER:
        raise ConflictError(
            code="work_order_closed",
            message=f"{work_order.wo_no} is {work_order.get_status_display()}. "
            "Appointments are for open work orders only.",
        )


def _technician_home(*, organization, work_order: WorkOrder, technician_user_id) -> uuid.UUID:
    """
    WHO MAY GO (the owner, 2026-12-03): somebody with DMS placed at the work
    order's territory OR ANYWHERE UNDER IT -- never above, never another
    branch of the tree. Their place there is where the appointment is filed.
    """
    home = None
    if technician_user_id:
        try:
            user_id = uuid.UUID(str(technician_user_id))
        except ValueError:
            user_id = None
        if user_id is not None:
            home = dms_place_within(
                organization=organization, territory_id=work_order.territory_id, user_id=user_id
            )
    if home is None:
        raise InvalidInputError(
            "Choose the technician.",
            field_errors=[
                FieldError(
                    field="technician_user_id",
                    code="not_assignable",
                    detail="Choose someone with DMS who is placed at the work order's "
                    "territory or under it.",
                )
            ],
        )
    return home


def _appointment_home(*, organization, work_order: WorkOrder, technician_user_id) -> uuid.UUID:
    """
    WHERE AN APPOINTMENT IS FILED: at its technician's place (`_technician_home`),
    or -- UNASSIGNED (the owner, 2026-12-07) -- at its work order's territory.
    """
    if not technician_user_id:
        return work_order.territory_id
    return _technician_home(
        organization=organization, work_order=work_order, technician_user_id=technician_user_id
    )


def _set_when(appointment: ServiceAppointment, fields: dict, *, before) -> str:
    """
    THE DATE AND TIMES: all three needed; it ends after it starts; a date set
    or changed now is not in the past (India's today), one left alone is kept.
    Answers how it was before, for the history, when it changed.
    """
    was = "" if before is None else _when_words(*before)
    for key in _WHEN:
        if key in fields:
            setattr(appointment, key, fields[key] or None)
    if not all(getattr(appointment, key) for key in _WHEN):
        raise InvalidInputError(message="Choose the date, the start time and the end time.")
    if appointment.end_time <= appointment.start_time:
        raise InvalidInputError(message="The appointment ends after it starts.")
    if (before is None or before[0] != appointment.scheduled_date) and (
        appointment.scheduled_date < quote_today()
    ):
        raise InvalidInputError(message="The appointment date cannot be in the past.")
    now = _when_words(appointment.scheduled_date, appointment.start_time, appointment.end_time)
    return was if was and was != now else ""


def _when_words(day, start, end) -> str:
    return f"{day:%d %b %Y} {start:%H:%M}-{end:%H:%M}"


def _book_services(
    appointment: ServiceAppointment, work_order: WorkOrder, line_ids, actor_user_id
) -> None:
    """
    The appointment's services become exactly `line_ids`: at least one; each a
    SERVICE line of this work order (never a part); none held by another
    appointment (one at a time -- a cancelled one lets go).
    """
    wanted: list[str] = []
    for raw in line_ids or ():
        try:
            line_id = str(uuid.UUID(str(raw)))
        except ValueError as error:
            raise InvalidInputError(message="That service is not on the work order.") from error
        if line_id not in wanted:
            wanted.append(line_id)
    if not wanted:
        raise InvalidInputError(message="Pick at least one of the work order's services.")
    lines = {
        str(line.id): line
        for line in WorkOrderItem.all_territories.filter(work_order=work_order, id__in=wanted)
    }
    for line_id in wanted:
        line = lines.get(line_id)
        if line is None:
            raise InvalidInputError(message=f"That service is not on {work_order.wo_no}.")
        if line.line_type != WorkOrderLineType.SERVICE:
            raise InvalidInputError(
                message=f"{line.item_name} is a part. An appointment takes services only."
            )
        holder = _holding_appointment(line, exclude=appointment)
        if holder is not None:
            raise ConflictError(
                code="service_booked",
                message=f"{line.item_name} is already on {_appointment_named(holder)}.",
            )
    ServiceAppointmentLine.all_territories.filter(appointment=appointment).exclude(
        work_order_item_id__in=wanted
    ).delete()
    have = {
        str(item_id)
        for item_id in ServiceAppointmentLine.all_territories.filter(
            appointment=appointment
        ).values_list("work_order_item_id", flat=True)
    }
    for line_id in wanted:
        if line_id not in have:
            ServiceAppointmentLine(
                appointment=appointment,
                work_order_item=lines[line_id],
                created_by_user_id=actor_user_id,
            ).save()


@tenant_atomic
def create_appointment(
    *,
    organization,
    work_order_id: uuid.UUID | str,
    actor_user_id: uuid.UUID,
    technician_user_id=None,
    line_ids=(),
    notes: str = "",
    **when,
) -> ServiceAppointment:
    """
    New appointment for an OPEN work order the person may see: one technician
    (placed at the work order's territory or under it) OR NONE YET (the owner,
    2026-12-07: assigned later), a date, a start and an end time, and some of
    the work order's free service lines. Filed at the technician's place, or
    at the work order's territory while unassigned; numbered
    SA/<code>/<FY>/<NNNN> there.
    """
    owner = when.pop(OWNER_FIELD, None)
    work_order = _lock_work_order(_get_work_order(work_order_id).id)
    _assert_work_order_open(work_order)
    home = _appointment_home(
        organization=organization, work_order=work_order, technician_user_id=technician_user_id
    )
    appointment = ServiceAppointment(
        work_order=work_order,
        territory_id=home,
        technician_user_id=technician_user_id or None,
        notes=(notes or "").strip(),
        created_by_user_id=actor_user_id,
    )
    _set_when(appointment, when, before=None)
    appointment.sa_no = next_number(ServiceAppointment, "sa_no", "SA", home)
    appointment.history = [
        _history_entry(actor_user_id=actor_user_id, to=AppointmentStatus.SCHEDULED)
    ]
    set_owner(appointment, owner)
    appointment.save()
    _book_services(appointment, work_order, line_ids, actor_user_id)
    return appointment


@tenant_atomic
def update_appointment(
    *, organization, appointment_id: uuid.UUID | str, actor_user_id: uuid.UUID, **fields
) -> ServiceAppointment:
    """
    Edit an open appointment (Scheduled or In Progress) of an open work order:
    date and times (a change is written to its history as a reschedule), the
    technician (who moves it to their place; None UNASSIGNS a Scheduled one,
    back to the work order's territory -- one in progress keeps somebody),
    notes, and its services (`line_ids`). Only the keys given change.
    """
    owner = fields.pop(OWNER_FIELD, None)
    appointment = _get_appointment(appointment_id)
    if appointment.status not in _OPEN_APPOINTMENT:
        raise ConflictError(
            code="appointment_closed",
            message=f"{appointment.sa_no} is {appointment.get_status_display()}. "
            "Take it back to change it.",
        )
    work_order = _lock_work_order(appointment.work_order_id)
    _assert_work_order_open(work_order)
    if "technician_user_id" in fields and str(fields["technician_user_id"] or None) != str(
        appointment.technician_user_id
    ):
        if not fields["technician_user_id"] and appointment.status != AppointmentStatus.SCHEDULED:
            raise ConflictError(
                code="appointment_needs_technician",
                message=f"{appointment.sa_no} is {appointment.get_status_display()}; "
                "it keeps a technician.",
            )
        appointment.territory_id = _appointment_home(
            organization=organization,
            work_order=work_order,
            technician_user_id=fields["technician_user_id"],
        )
        appointment.technician_user_id = fields["technician_user_id"] or None
    rescheduled_from = _set_when(
        appointment,
        fields,
        before=(appointment.scheduled_date, appointment.start_time, appointment.end_time),
    )
    if "notes" in fields:
        appointment.notes = (fields["notes"] or "").strip()
    if rescheduled_from:
        appointment.history = [
            *appointment.history,
            _history_entry(
                actor_user_id=actor_user_id,
                to=appointment.status,
                from_=appointment.status,
                reason=f"Rescheduled from {rescheduled_from}.",
            ),
        ]
    appointment.updated_by_user_id = actor_user_id
    set_owner(appointment, owner)
    appointment.save()
    # Its services live where it lives.
    ServiceAppointmentLine.all_territories.filter(appointment=appointment).update(
        territory_id=appointment.territory_id
    )
    if "line_ids" in fields:
        _book_services(appointment, work_order, fields["line_ids"], actor_user_id)
    return appointment


@tenant_atomic
def set_appointment_status(
    *,
    appointment_id: uuid.UUID | str,
    actor_user_id: uuid.UUID,
    status: str,
    reason: str = "",
    by_report: bool = False,
) -> ServiceAppointment:
    """
    Move an appointment along `APPOINTMENT_MOVES`, only while its work order is
    open. Cancelling needs a reason and frees its services; taking a cancelled
    one back needs them still free. THE WORK ORDER FOLLOWS (its request with it):

    - STARTING one moves a New work order to In Progress;
    - COMPLETING the last one -- every service done on a completed appointment,
      none still open -- COMPLETES the work order (the owner, 2026-12-03);
    - TAKING a completed one BACK reopens a completed work order (the job is
      not done after all) -- the one move allowed on a closed work order.

    A VISIT MUST HAVE A SIGNED SERVICE REPORT (the owner, 2026-12-08): it is
    COMPLETED only by its report being signed (`by_report`), and a completed
    one with a signed report is taken back only by REOPENING that report --
    never by hand, which would leave a signed report on an unfinished visit.
    """
    appointment = _get_appointment(appointment_id)
    current = appointment.status
    if status not in APPOINTMENT_MOVES.get(current, frozenset()):
        wanted = (
            AppointmentStatus(status).label if status in AppointmentStatus.values else status
        )
        raise ConflictError(
            code="invalid_status_move",
            message=f"{appointment.sa_no} is {appointment.get_status_display()}; "
            f"it cannot become {wanted}.",
        )
    reason = (reason or "").strip()
    if status == AppointmentStatus.CANCELLED and not reason:
        raise InvalidInputError(message="Say why the appointment is cancelled.")
    if not by_report:
        report = AppointmentReport.all_territories.filter(appointment=appointment).first()
        if status == AppointmentStatus.COMPLETED:
            raise ConflictError(
                code="report_not_signed",
                message=f"{appointment.sa_no} is completed by signing its service report.",
            )
        if report is not None and report.status == ReportState.SIGNED:
            raise ConflictError(
                code="report_signed",
                message=f"{appointment.sa_no}'s {_report_named(report)} is signed. "
                "Reopen the report instead.",
            )
    # UNASSIGNED (2026-12-07): nobody can start a visit nobody is going on.
    if status == AppointmentStatus.IN_PROGRESS and not appointment.technician_user_id:
        raise ConflictError(
            code="appointment_unassigned",
            message=f"{appointment.sa_no} has no technician yet. Assign one to start it.",
        )
    work_order = _lock_work_order(appointment.work_order_id)
    reopening_the_job = (
        current == AppointmentStatus.COMPLETED
        and status == AppointmentStatus.IN_PROGRESS
        and work_order.status == WorkOrderStatus.COMPLETED
    )
    if not reopening_the_job:
        _assert_work_order_open(work_order)
    if current == AppointmentStatus.CANCELLED:
        for link in ServiceAppointmentLine.all_territories.filter(
            appointment=appointment
        ).select_related("work_order_item"):
            holder = _holding_appointment(link.work_order_item, exclude=appointment)
            if holder is not None:
                raise ConflictError(
                    code="service_booked",
                    message=f"{link.work_order_item.item_name} is on "
                    f"{_appointment_named(holder)} now, so {appointment.sa_no} cannot be "
                    "taken back.",
                )
    now = timezone.now()
    appointment.status = status
    if status == AppointmentStatus.IN_PROGRESS and appointment.started_at is None:
        appointment.started_at = now
    if status == AppointmentStatus.SCHEDULED:
        appointment.started_at = None
    appointment.completed_at = now if status == AppointmentStatus.COMPLETED else None
    appointment.cancelled_at = now if status == AppointmentStatus.CANCELLED else None
    appointment.cancel_reason = reason if status == AppointmentStatus.CANCELLED else ""
    appointment.history = [
        *appointment.history,
        _history_entry(actor_user_id=actor_user_id, to=status, from_=current, reason=reason),
    ]
    appointment.updated_by_user_id = actor_user_id
    appointment.save()
    _work_order_follows(appointment, work_order, status, reopening_the_job, actor_user_id)
    return appointment


def _work_order_follows(
    appointment: ServiceAppointment,
    work_order: WorkOrder,
    status: str,
    reopening_the_job: bool,
    actor_user_id,
) -> None:
    """
    THE WORK ORDER FOLLOWS ITS VISITS (its request with it). A job spans
    territories -- the visit is filed at its technician's place, the work order
    where the job lives, often above -- so the work order is read and moved
    past the walls (`_lock_work_order`, `all_territories`): a branch technician
    starting their own visit moves a dealer's work order they cannot see.
    """
    if status == AppointmentStatus.IN_PROGRESS and work_order.status == WorkOrderStatus.NEW:
        _apply_work_order_move(
            work_order,
            WorkOrderStatus.IN_PROGRESS,
            actor_user_id=actor_user_id,
            reason=f"Appointment {appointment.sa_no} started.",
        )
    elif (
        status == AppointmentStatus.COMPLETED
        and work_order.status == WorkOrderStatus.IN_PROGRESS
        and _all_services_done(work_order)
    ):
        _apply_work_order_move(
            work_order,
            WorkOrderStatus.COMPLETED,
            actor_user_id=actor_user_id,
            reason=f"All services done; appointment {appointment.sa_no} completed.",
        )
    elif reopening_the_job:
        _apply_work_order_move(
            work_order,
            WorkOrderStatus.IN_PROGRESS,
            actor_user_id=actor_user_id,
            reason=f"Appointment {appointment.sa_no} reopened.",
        )


@tenant_atomic
def delete_appointment(*, appointment_id: uuid.UUID | str, actor_user_id: uuid.UUID) -> None:
    """Delete a Scheduled appointment (made by mistake); once started, cancel it instead."""
    appointment = _get_appointment(appointment_id)
    if appointment.status != AppointmentStatus.SCHEDULED:
        raise ConflictError(
            code="appointment_not_scheduled",
            message=f"{appointment.sa_no} is {appointment.get_status_display()}. "
            "Cancel it instead of deleting it.",
        )
    # Started once (cancelled, then taken back): it may have a report, which
    # keeps it -- named, not the database's PROTECT (CLAUDE.md).
    report = AppointmentReport.all_territories.filter(appointment=appointment).first()
    if report is not None:
        raise ConflictError(
            code="appointment_has_report",
            message=f"{appointment.sa_no} has {_report_named(report)}. Cancel it instead.",
        )
    appointment.delete()


# ============================================================================
# Service reports, after Zoho FSM (the owner, 2026-12-08) -- one per appointment
# ============================================================================

#: How long a sign link works (as an invitation's, C62).
SIGN_LINK_LIFETIME = datetime.timedelta(days=7)
REPORT_TEXT_FIELDS = ("findings", "remarks")
#: The largest signature and photo a report takes.
SIGNATURE_MAX_BYTES = 1024 * 1024
PHOTO_MAX_BYTES = 10 * 1024 * 1024


def _checked_image(file, *, what: str, max_bytes: int, kinds: tuple[str, ...]):
    """
    A SIGNATURE OR PHOTO IS AN IMAGE, KNOWN BY ITS BYTES (2026-12-08): its first
    bytes must be one of `kinds` (PNG, JPEG, WebP) whatever its name or claimed
    type say, and it is no bigger than `max_bytes`. It is stored under the type
    its bytes are, so it is always sent as that -- never as a page.
    """
    from config.private_files import image_kind

    size = getattr(file, "size", None)
    if size is not None and size > max_bytes:
        raise InvalidInputError(
            message=f"The {what} is too large (at most {max_bytes // (1024 * 1024)} MB)."
        )
    file.seek(0)
    head = file.read(16)
    file.seek(0)
    kind = image_kind(head)
    if kind not in kinds:
        raise InvalidInputError(message=f"The {what} must be a picture ({', '.join(kinds)}).")
    file.name = f"{what.replace(' ', '-')}.{kind}"
    return file


def _get_report(report_id: uuid.UUID | str) -> AppointmentReport:
    """A report the person may see: it is seen like its appointment."""
    report = AppointmentReport.objects.filter(id=report_id).first()
    if report is None or not ServiceAppointment.objects.filter(id=report.appointment_id).exists():
        raise not_found("Service report")
    return report


def _lock_report(report_id: uuid.UUID | str) -> AppointmentReport:
    seen = _get_report(report_id)
    return (
        AppointmentReport.all_territories.select_for_update()
        .select_related("appointment")
        .get(id=seen.id)
    )


def _report_event(report: AppointmentReport, *, actor_user_id, reason: str, to=None, from_=None):
    report.history = [
        *report.history,
        _history_entry(
            actor_user_id=actor_user_id, to=to or report.status, from_=from_, reason=reason
        ),
    ]


def _assert_draft(report: AppointmentReport) -> None:
    if report.status == ReportState.SIGNED:
        raise ConflictError(
            code="report_signed",
            message=f"{report.sr_no} is signed. Reopen it to change it.",
        )


def _clear_signature(report: AppointmentReport, who: str) -> None:
    field = getattr(report, f"{who}_signature")
    if field:
        field.delete(save=False)
    setattr(report, f"{who}_signature", "")
    setattr(report, f"{who}_signed_at", None)


def _content_changed(report: AppointmentReport, *, actor_user_id) -> None:
    """
    A SIGNATURE VOUCHES FOR WHAT IT SAW: changing a draft clears the
    technician's signature and kills any sign link, so nobody signs a report
    that changed underneath them.
    """
    if report.technician_signature or report.sign_token:
        _clear_signature(report, "technician")
        report.technician_signed_by_user_id = None
        report.sign_token = None
        report.sign_token_expires_at = None
        _report_event(
            report,
            actor_user_id=actor_user_id,
            reason="The report changed: the technician's signature and any sign link were cleared.",
        )


def _report_line_from(item: WorkOrderItem, position: int, actor_user_id) -> AppointmentReportItem:
    return AppointmentReportItem(
        product=item.product,
        item_name=item.item_name or (item.product.name if item.product else "Item"),
        line_type=item.line_type,
        quantity=item.quantity,
        description=item.description,
        position=position,
        created_by_user_id=actor_user_id,
    )


@tenant_atomic
def create_appointment_report(
    *, appointment_id: uuid.UUID | str, actor_user_id: uuid.UUID
) -> AppointmentReport:
    """
    NEW SERVICE REPORT (the owner, 2026-12-08): for an appointment the person
    may see that is IN PROGRESS -- the visit has started, so somebody is on it.
    One per appointment. Its lines start as THE APPOINTMENT'S SERVICES and THE
    WORK ORDER'S PARTS, which the technician then edits; the work order itself
    never changes. Filed where the appointment lives; SR/<code>/<FY>/<NNNN>.
    """
    appointment = _get_appointment(appointment_id)
    if appointment.status != AppointmentStatus.IN_PROGRESS:
        raise ConflictError(
            code="appointment_not_in_progress",
            message=f"{appointment.sa_no} is {appointment.get_status_display()}. "
            "A service report is written for a visit in progress.",
        )
    existing = AppointmentReport.all_territories.filter(appointment=appointment).first()
    if existing is not None:
        raise ConflictError(
            code="report_exists",
            message=f"{appointment.sa_no} already has service report {existing.sr_no}.",
        )
    report = AppointmentReport(appointment=appointment, created_by_user_id=actor_user_id)
    report.sr_no = next_number(AppointmentReport, "sr_no", "SR", appointment.territory_id)
    report.history = [_history_entry(actor_user_id=actor_user_id, to=ReportState.DRAFT)]
    report.save()

    services_done = [
        link.work_order_item
        for link in ServiceAppointmentLine.all_territories.filter(appointment=appointment)
        .select_related("work_order_item__product")
        .order_by("created_at")
    ]
    parts = list(
        WorkOrderItem.all_territories.filter(
            work_order_id=appointment.work_order_id, line_type=WorkOrderLineType.PART
        )
        .select_related("product")
        .order_by("created_at")
    )
    for position, item in enumerate([*services_done, *parts], start=1):
        line = _report_line_from(item, position, actor_user_id)
        line.report = report
        line.save()
    return report


def _write_report_items(report: AppointmentReport, items, actor_user_id) -> None:
    """
    The report's lines become exactly `items`. A NEW line is an active item and
    a quantity of at least 1 (Service or Part as the item says); a line SENT
    WITH ITS `id` and no item -- one copied from an old work order line that
    had none -- keeps its name.
    """
    existing = {
        str(line.id): line
        for line in AppointmentReportItem.all_territories.filter(report=report)
    }
    # R3: an item new to this report fits its territory; lines keep theirs.
    assert_lines_fit(
        [item.get("product_id") for item in items or ()],
        report.territory_id,
        kept={line.product_id for line in existing.values()},
    )
    rows = []
    for index, item in enumerate(items or (), start=1):
        quantity = int(item.get("quantity") or 0)
        if quantity < 1:
            raise InvalidInputError(message=f"Line {index}: the quantity is at least 1.")
        note = (item.get("description") or "").strip()[:500]
        if item.get("product_id"):
            product = ProductCatalog.all_territories.filter(
                id=item["product_id"], is_active=True
            ).first()
            if product is None:
                raise InvalidInputError(
                    message=f"Line {index}: that item no longer exists. Pick it again."
                )
            rows.append(
                AppointmentReportItem(
                    report=report,
                    product=product,
                    item_name=product.name[:255],
                    line_type=_line_type(product),
                    quantity=quantity,
                    description=note,
                    position=index,
                    created_by_user_id=actor_user_id,
                )
            )
            continue
        kept = existing.get(str(item.get("id") or ""))
        if kept is None:
            raise InvalidInputError(message=f"Line {index}: pick an item.")
        rows.append(
            AppointmentReportItem(
                report=report,
                product=kept.product,
                item_name=kept.item_name,
                line_type=kept.line_type,
                quantity=quantity,
                description=note,
                position=index,
                created_by_user_id=actor_user_id,
            )
        )
    AppointmentReportItem.all_territories.filter(report=report).delete()
    for row in rows:
        row.save()


@tenant_atomic
def update_appointment_report(
    *, report_id: uuid.UUID | str, actor_user_id: uuid.UUID, **fields
) -> AppointmentReport:
    """
    Edit a DRAFT report: findings, remarks, and its lines (`items` replaces
    them). Only the keys given change; any change clears the technician's
    signature and kills the sign link (`_content_changed()`).
    """
    owner = fields.pop(OWNER_FIELD, None)
    report = _lock_report(report_id)
    _assert_draft(report)
    changed = False
    for key in REPORT_TEXT_FIELDS:
        if key in fields:
            setattr(report, key, (fields[key] or "").strip())
            changed = True
    if fields.get("items") is not None:
        _write_report_items(report, fields["items"], actor_user_id)
        changed = True
    if changed:
        _content_changed(report, actor_user_id=actor_user_id)
    report.updated_by_user_id = actor_user_id
    set_owner(report, owner)
    report.save()
    return report


@tenant_atomic
def add_report_photo(
    *, report_id: uuid.UUID | str, actor_user_id: uuid.UUID, file, caption: str = ""
) -> AppointmentReportPhoto:
    """A photo on a DRAFT report, in the private store. The report changed."""
    report = _lock_report(report_id)
    _assert_draft(report)
    if not file:
        raise InvalidInputError(message="Choose the photo to upload.")
    file = _checked_image(
        file, what="photo", max_bytes=PHOTO_MAX_BYTES, kinds=("png", "jpg", "webp")
    )
    photo = AppointmentReportPhoto(
        report=report,
        caption=(caption or "").strip()[:255],
        created_by_user_id=actor_user_id,
    )
    photo.file = file
    photo.save()
    _content_changed(report, actor_user_id=actor_user_id)
    report.save()
    return photo


@tenant_atomic
def delete_report_photo(
    *, report_id: uuid.UUID | str, photo_id: uuid.UUID | str, actor_user_id: uuid.UUID
) -> None:
    """Take a photo off a DRAFT report, and its file with it. The report changed."""
    report = _lock_report(report_id)
    _assert_draft(report)
    photo = AppointmentReportPhoto.all_territories.filter(report=report, id=photo_id).first()
    if photo is None:
        raise not_found("Photo")
    photo.file.delete(save=False)
    photo.delete()
    _content_changed(report, actor_user_id=actor_user_id)
    report.save()


def is_the_technician(report: AppointmentReport, user_id) -> bool:
    """
    ONLY THE VISIT'S OWN TECHNICIAN signs as the technician, and hands the
    device to the customer (the owner, 2026-12-09): a signature says "I did
    this visit". A manager above them reads the report but signs nothing.
    """
    technician = report.appointment.technician_user_id
    return technician is not None and str(technician) == str(user_id)


def may_send_sign_link(report: AppointmentReport, user_id) -> bool:
    """
    A SIGN LINK is sent by the technician OR anybody above them on the chart
    (the owner, 2026-12-09) -- a manager may send it to a customer who was not
    there. "Above them" is the people test: the technician is somebody whose
    records the sender sees (`visible_people`; everybody's for the owner).
    """
    if is_the_technician(report, user_id):
        return True
    technician = report.appointment.technician_user_id
    if technician is None:
        return False
    people = visible_people.get()
    # NOT_SET is nobody having decided: fail closed, never "everybody".
    return people is None or (people is not NOT_SET and technician in people)


def _assert_the_technician(report: AppointmentReport, actor_user_id, *, what: str) -> None:
    if not is_the_technician(report, actor_user_id):
        raise AuthorizationError(
            code="not_the_technician",
            message=f"Only the technician on {report.appointment.sa_no} {what}.",
        )


def _assert_may_send_link(report: AppointmentReport, actor_user_id) -> None:
    if not may_send_sign_link(report, actor_user_id):
        raise AuthorizationError(
            code="not_above_the_technician",
            message=f"Only the technician on {report.appointment.sa_no}, or somebody above "
            "them, sends its sign link.",
        )


def _assert_has_lines(report: AppointmentReport) -> None:
    if not AppointmentReportItem.all_territories.filter(report=report).exists():
        raise InvalidInputError(message=f"{report.sr_no} has no services or parts. Add one first.")


@tenant_atomic
def sign_as_technician(
    *, report_id: uuid.UUID | str, actor_user_id: uuid.UUID, signature
) -> AppointmentReport:
    """
    THE TECHNICIAN SIGNS FIRST (the owner, 2026-12-08): a DRAFT with at least
    one line. Signing again replaces the signature. Who signed is recorded.
    """
    report = _lock_report(report_id)
    _assert_the_technician(report, actor_user_id, what="signs as the technician")
    _assert_draft(report)
    _assert_has_lines(report)
    if not signature:
        raise InvalidInputError(message="The technician's signature is missing.")
    signature = _checked_image(
        signature, what="signature", max_bytes=SIGNATURE_MAX_BYTES, kinds=("png", "jpg")
    )
    _clear_signature(report, "technician")
    report.technician_signature = signature
    report.technician_signed_at = timezone.now()
    report.technician_signed_by_user_id = actor_user_id
    _report_event(report, actor_user_id=actor_user_id, reason="Signed by the technician.")
    report.updated_by_user_id = actor_user_id
    report.save()
    return report


def _customer_signs(
    report: AppointmentReport, *, customer_name: str, signature, via: str, actor_user_id
) -> AppointmentReport:
    """
    THE CUSTOMER'S SIGNATURE LOCKS THE REPORT AND COMPLETES ITS APPOINTMENT
    (the owner, 2026-12-08) -- the work order follows, as it always has.
    """
    _assert_draft(report)
    _assert_has_lines(report)
    if not report.technician_signature:
        raise ConflictError(
            code="technician_not_signed",
            message=f"The technician signs {report.sr_no} first.",
        )
    name = (customer_name or "").strip()
    if not name:
        raise InvalidInputError(message="Give the name of the person signing for the customer.")
    if not signature:
        raise InvalidInputError(message="The customer's signature is missing.")
    signature = _checked_image(
        signature, what="signature", max_bytes=SIGNATURE_MAX_BYTES, kinds=("png", "jpg")
    )
    report.customer_name = name[:255]
    report.customer_signature = signature
    report.customer_signed_at = timezone.now()
    report.customer_signed_via = via
    report.sign_token = None
    report.sign_token_expires_at = None
    report.status = ReportState.SIGNED
    how = "through the sign link" if via == SignedVia.LINK else "on the device"
    _report_event(
        report,
        actor_user_id=actor_user_id,
        to=ReportState.SIGNED,
        from_=ReportState.DRAFT,
        reason=f"Signed by {report.customer_name} for the customer, {how}.",
    )
    report.save()
    # The visit follows its signed report. Only the visit's own technician (or
    # the public link) gets here, so the visit is theirs; the WORK ORDER
    # moving with it is the consequence (`_work_order_follows`).
    _drop_unreported_services(report, actor_user_id=actor_user_id)
    set_appointment_status(
        appointment_id=report.appointment_id,
        actor_user_id=actor_user_id,
        status=AppointmentStatus.COMPLETED,
        reason=f"Service report {report.sr_no} signed by the customer.",
        by_report=True,
    )
    return report


def _drop_unreported_services(report: AppointmentReport, *, actor_user_id) -> None:
    """
    A SERVICE NOT ON THE SIGNED REPORT WAS NOT DONE (the owner, 2026-12-09,
    Q126 (c)): signing takes it OFF THE VISIT, so completing the visit does not
    count it done and the work order stays open for another visit to do it.
    The visit's history names what was taken off. The work order's own lines
    never change (the report is a separate record).

    A booked service is "on the report" when a report line is the SAME ITEM
    (or, for an old line with no item, the same name) -- one report line
    answers for one booked line, so two booked "Filter replacement"s need two
    on the report. Quantities are not compared.
    """
    on_report = [
        (line.product_id, line.item_name)
        for line in AppointmentReportItem.all_territories.filter(report=report)
    ]
    dropped = []
    for link in (
        ServiceAppointmentLine.all_territories.filter(appointment_id=report.appointment_id)
        .select_related("work_order_item")
        .order_by("created_at")
    ):
        booked = link.work_order_item
        match = next(
            (
                index
                for index, (product_id, name) in enumerate(on_report)
                if (product_id == booked.product_id if booked.product_id else (
                    product_id is None and name == booked.item_name
                ))
            ),
            None,
        )
        if match is not None:
            on_report.pop(match)
            continue
        dropped.append(booked.item_name)
        link.delete()
    if not dropped:
        return
    appointment = ServiceAppointment.all_territories.select_for_update().get(
        id=report.appointment_id
    )
    appointment.history = [
        *appointment.history,
        _history_entry(
            actor_user_id=actor_user_id,
            to=appointment.status,
            from_=appointment.status,
            reason=f"Taken off, not on signed service report {report.sr_no}: "
            f"{', '.join(dropped)}. The work order waits for another visit to do "
            f"{'it' if len(dropped) == 1 else 'them'}.",
        ),
    ]
    appointment.save(update_fields=["history", "updated_at"])


@tenant_atomic
def sign_as_customer(
    *,
    report_id: uuid.UUID | str,
    actor_user_id: uuid.UUID,
    customer_name: str,
    signature,
) -> AppointmentReport:
    """
    The customer signs ON THE TECHNICIAN'S DEVICE, after the technician -- the
    technician's own device, so only they hand it over (2026-12-09).
    """
    report = _lock_report(report_id)
    _assert_the_technician(report, actor_user_id, what="hands the device to the customer")
    return _customer_signs(
        report,
        customer_name=customer_name,
        signature=signature,
        via=SignedVia.DEVICE,
        actor_user_id=actor_user_id,
    )


@tenant_atomic
def issue_sign_link(*, report_id: uuid.UUID | str, actor_user_id: uuid.UUID) -> AppointmentReport:
    """
    A SIGN LINK for a customer who was not there (the owner, 2026-12-08): a new
    token -- the old one stops working -- valid seven days, single use. Only
    once the technician has signed: the customer signs what the technician
    vouched for.
    """
    report = _lock_report(report_id)
    _assert_may_send_link(report, actor_user_id)
    _assert_draft(report)
    if not report.technician_signature:
        raise ConflictError(
            code="technician_not_signed",
            message=f"The technician signs {report.sr_no} before a sign link is sent.",
        )
    report.sign_token = uuid.uuid4()
    report.sign_token_expires_at = timezone.now() + SIGN_LINK_LIFETIME
    _report_event(report, actor_user_id=actor_user_id, reason="Sign link made for the customer.")
    report.save()
    return report


def report_for_sign_token(token: uuid.UUID | str) -> AppointmentReport:
    """
    The report a sign link opens -- a draft whose link has not expired. Anything
    else (unknown, expired, replaced, already signed) is NOT FOUND, never why.
    """
    try:
        token = uuid.UUID(str(token))
    except ValueError as error:
        raise not_found("Sign link") from error
    report = AppointmentReport.all_territories.filter(
        sign_token=token, status=ReportState.DRAFT
    ).first()
    if report is None or not report.sign_token_expires_at or (
        report.sign_token_expires_at <= timezone.now()
    ):
        raise not_found("Sign link")
    return report


@tenant_atomic
def sign_by_link(*, token: uuid.UUID | str, customer_name: str, signature) -> AppointmentReport:
    """
    THE CUSTOMER SIGNS THROUGH THE LINK, signed in as nobody: recorded as by
    the technician who signed (the visit's own person), saying it came by link.
    The link dies with it.
    """
    seen = report_for_sign_token(token)
    report = (
        AppointmentReport.all_territories.select_for_update()
        .select_related("appointment")
        .get(id=seen.id)
    )
    return _customer_signs(
        report,
        customer_name=customer_name,
        signature=signature,
        via=SignedVia.LINK,
        actor_user_id=report.technician_signed_by_user_id,
    )


@tenant_atomic
def reopen_appointment_report(
    *, report_id: uuid.UUID | str, actor_user_id: uuid.UUID, reason: str
) -> AppointmentReport:
    """
    REOPEN A SIGNED REPORT, with why: back to Draft with BOTH signatures
    cleared (they vouched for the report as it was), and its appointment back
    to In Progress -- which reopens a completed work order, as taking a
    completed appointment back always has.
    """
    report = _lock_report(report_id)
    if report.status != ReportState.SIGNED:
        raise ConflictError(code="report_not_signed", message=f"{report.sr_no} is a draft.")
    reason = (reason or "").strip()
    if not reason:
        raise InvalidInputError(message="Say why the service report is reopened.")
    _clear_signature(report, "technician")
    _clear_signature(report, "customer")
    report.technician_signed_by_user_id = None
    report.customer_name = ""
    report.customer_signed_via = ""
    report.status = ReportState.DRAFT
    _report_event(
        report,
        actor_user_id=actor_user_id,
        to=ReportState.DRAFT,
        from_=ReportState.SIGNED,
        reason=reason,
    )
    report.updated_by_user_id = actor_user_id
    report.save()
    if report.appointment.status == AppointmentStatus.COMPLETED:
        set_appointment_status(
            appointment_id=report.appointment_id,
            actor_user_id=actor_user_id,
            status=AppointmentStatus.IN_PROGRESS,
            reason=f"Service report {report.sr_no} reopened: {reason}",
            by_report=True,
        )
    return report

# ============================================================================
# AMC plans -- THE CONTRACT ONLY (the owner, 2026-12-04; split 2026-12-07)
# ============================================================================


def add_months(day: datetime.date, months: int) -> datetime.date:
    """`day` moved on by whole months, clamped to the month's end (31 Jan + 1 = 28/29 Feb)."""
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    last = calendar.monthrange(year, month)[1]
    return day.replace(year=year, month=month, day=min(day.day, last))


def amc_end_date(start: datetime.date, tenure_months: int) -> datetime.date:
    """
    THE LAST DAY OF THE AMC (the owner, 2026-12-04): the day before the same
    date `tenure_months` later -- 4 Dec 2026 for 1 year ends 3 Dec 2027. When
    that date does not exist (31 Jan + 3 months), the contract runs to the end
    of the shorter month (30 Apr).
    """
    index = start.month - 1 + tenure_months
    year, month = start.year + index // 12, index % 12 + 1
    last = calendar.monthrange(year, month)[1]
    if start.day > last:
        return datetime.date(year, month, last)
    return datetime.date(year, month, start.day) - datetime.timedelta(days=1)


def amc_visit_dates(
    start: datetime.date, end: datetime.date, frequency: str
) -> list[datetime.date]:
    """
    Kept for SCHEDULED MAINTENANCE (the split, 2026-12-07), which owns the visits.
    THE PLANNED VISITS (the owner, 2026-12-04): the first on the start date, then
    one every `frequency` months while still inside the period (both ends
    included). Each date is counted FROM THE START, so a day clamped in a short
    month does not drift (31 Jan, 28 Feb, 31 Mar -- not 28 Mar).
    """
    step = AMC_FREQUENCY_MONTHS[frequency]
    dates = []
    while (due := add_months(start, step * len(dates))) <= end:
        dates.append(due)
    return dates


def amc_plan_state(plan: AmcPlan, today: datetime.date | None = None) -> str:
    """
    What lists show (2026-12-04), worked out, never stored: CANCELLED; else
    UPCOMING before its start, EXPIRED after its end, ACTIVE in between -- on
    India's date, as a quote's validity is.
    """
    if plan.status == AmcPlanStatus.CANCELLED:
        return "CANCELLED"
    today = today or quote_today()
    if today < plan.start_date:
        return "UPCOMING"
    if today > plan.end_date:
        return "EXPIRED"
    return "ACTIVE"


def _get_amc_plan(plan_id: uuid.UUID | str) -> AmcPlan:
    """A plan the person may see; another territory's or a colleague's is not found."""
    plan = AmcPlan.objects.filter(id=plan_id).first()
    if plan is None:
        raise not_found("AMC plan")
    return plan


def _amc_assets(customer: Customer, asset_ids) -> list[Asset]:
    """
    ONE OR MORE OF THE CUSTOMER'S ACTIVE ASSETS (the owner: several per plan).
    Their rows are locked first, so two plans saved at once for one machine
    queue up and the second sees the first (`_assert_no_double_cover`).
    """
    ids = [str(a) for a in asset_ids or ()]
    if not ids:
        raise InvalidInputError(message="Pick the assets the AMC covers (at least one).")
    list(Asset.all_territories.select_for_update().filter(id__in=ids).values_list("id", flat=True))
    assets = _request_assets(ids)
    _assert_assets_belong(assets, customer, None)
    return assets


def _assert_no_double_cover(
    assets: list[Asset],
    start: datetime.date,
    end: datetime.date,
    *,
    exclude_plan_id: uuid.UUID | None = None,
) -> None:
    """
    NO DOUBLE COVER (the owner, 2026-12-04): an asset is in at most one live
    (not cancelled) plan on any day. Checked across EVERY plan
    (`all_territories`), seen or not -- but a plan the person may not see is
    not named.
    """
    clash = (
        AmcPlanAsset.all_territories.filter(
            asset__in=assets,
            plan__status=AmcPlanStatus.ACTIVE,
            plan__start_date__lte=end,
            plan__end_date__gte=start,
        )
        .exclude(plan_id=exclude_plan_id)
        .select_related("plan", "asset")
        .first()
    )
    if clash is None:
        return
    seen = AmcPlan.objects.filter(id=clash.plan_id).exists()
    which = (
        f"AMC plan {clash.plan.amc_no} "
        f"({clash.plan.start_date:%d %b %Y} to {clash.plan.end_date:%d %b %Y})"
        if seen
        else "another AMC plan"
    )
    raise ConflictError(
        code="asset_already_under_amc",
        message=f"{clash.asset.name} is already under {which} for part of that period. "
        "A renewal starts after the old plan ends.",
    )


def _set_amc_fields(plan: AmcPlan, fields: dict) -> None:
    """
    Start, tenure and notes, as given. THE END DATE IS NEVER
    TAKEN FROM THE CALLER (the owner, 2026-12-04): it is worked out from the
    start and the tenure (`amc_end_date()`); an `end_date` sent is ignored.
    The type is `_set_amc_type()`'s.
    """
    if "tenure_months" in fields:
        if fields["tenure_months"] not in AmcTenure.values:
            raise InvalidInputError(message=f"Unknown tenure months: {fields['tenure_months']}.")
        plan.tenure_months = fields["tenure_months"]
    if "start_date" in fields:
        plan.start_date = fields["start_date"] or None
    if "notes" in fields:
        plan.notes = (fields["notes"] or "").strip()
    if not plan.start_date:
        raise InvalidInputError(message="Give the AMC's start date.")
    plan.end_date = amc_end_date(plan.start_date, plan.tenure_months)


def _clean_clauses(clauses) -> list[str]:
    """Clauses as sent: each stripped, empty ones dropped, in the order given."""
    return [text for text in ((c or "").strip() for c in clauses or ()) if text]


def _write_plan_clauses(plan: AmcPlan, clauses: list[str], actor_user_id) -> None:
    """The plan's clauses become exactly these, in this order."""
    AmcPlanClause.all_territories.filter(plan=plan).delete()
    for position, text in enumerate(clauses, start=1):
        AmcPlanClause.objects.create(
            plan=plan, text=text, position=position, created_by_user_id=actor_user_id
        )


def _set_amc_type(plan: AmcPlan, plan_type_id) -> bool:
    """
    THE PLAN'S TYPE (the organisation's own, 2026-12-07): an ACTIVE type when
    picked; a plan may keep an inactive one it already has. Says whether it
    changed (a new type brings its clauses unless clauses are sent).

    ONLY A TYPE THAT FITS THE PLAN'S TERRITORY (R4): its own, or one the
    organisation shares. Any other looks like one that does not exist.
    """
    if not plan_type_id:
        raise InvalidInputError(message="Choose the AMC type.")
    if plan.plan_type_id and str(plan.plan_type_id) == str(plan_type_id):
        return False
    plan.plan_type = amc_type_for_record(plan_type_id, plan.territory_id)
    return True


def _type_clauses(plan_type: AmcPlanType) -> list[str]:
    return list(plan_type.clauses.order_by("position", "created_at").values_list("text", flat=True))


@tenant_atomic
def create_amc_plan(
    *,
    territory_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    customer_id: uuid.UUID | str | None = None,
    asset_ids=(),
    plan_type_id: uuid.UUID | str | None = None,
    clauses=None,
    **fields,
) -> AmcPlan:
    """
    NEW AMC PLAN -- THE CONTRACT (the owner, 2026-12-04; split 2026-12-07): a
    customer, one or more of its active assets, the type, the period (a start
    date and a tenure; the end worked out), notes. The period may start in the
    past (a contract signed before it is entered). Refused while any of the
    assets is under another live plan for part of the period. How often each
    asset is serviced is SCHEDULED MAINTENANCE's.
    """
    owner = fields.pop(OWNER_FIELD, None)
    customer, _ = _asset_party(customer_id, None, missing="Choose the customer the AMC is with.")
    assets = _amc_assets(customer, asset_ids)
    plan = AmcPlan(territory_id=territory_id, customer=customer, created_by_user_id=actor_user_id)
    _set_amc_type(plan, plan_type_id)
    _set_amc_fields(plan, fields)
    _assert_no_double_cover(assets, plan.start_date, plan.end_date)
    plan.amc_no = next_number(AmcPlan, "amc_no", "AMC", territory_id)
    plan.history = [_history_entry(actor_user_id=actor_user_id, to=AmcPlanStatus.ACTIVE)]
    set_owner(plan, owner)
    plan.save()
    for asset in assets:
        AmcPlanAsset.objects.create(plan=plan, asset=asset, created_by_user_id=actor_user_id)
    # THE TYPE'S CLAUSES ARE COPIED ONTO THE PLAN (2026-12-07), unless the form
    # sent its own (edited from them).
    _write_plan_clauses(
        plan,
        _clean_clauses(clauses) if clauses is not None else _type_clauses(plan.plan_type),
        actor_user_id,
    )
    return plan


def _assert_schedules_still_fit(plan: AmcPlan, assets: list[Asset]) -> None:
    """
    A PLAN'S EDIT MAY NOT PULL THE GROUND FROM UNDER ITS SCHEDULES (Scheduled
    Maintenance, 2026-12-07):
    - an asset is not taken off the plan while a schedule (any, cancelled too)
      is for it -- named;
    - the period may not move so that an Active schedule's first visit falls
      outside it -- named. Otherwise its dates are simply worked out again.
    """
    keep = {asset.id for asset in assets}
    schedules = MaintenanceSchedule.all_territories.filter(plan=plan).select_related("asset")
    for schedule in schedules:
        if schedule.asset_id not in keep:
            raise ConflictError(
                code="asset_on_schedule",
                message=f"{schedule.sm_no} services {schedule.asset.name}, so it cannot be "
                f"taken off {plan.amc_no}.",
            )
        if schedule.status == MaintenanceScheduleStatus.ACTIVE and not (
            plan.start_date <= schedule.first_visit_date <= plan.end_date
        ):
            raise ConflictError(
                code="schedule_outside_period",
                message=f"{schedule.sm_no}'s first visit ({schedule.first_visit_date:%d %b %Y}) "
                "would fall outside the new period. Change that schedule first.",
            )


@tenant_atomic
def update_amc_plan(*, plan_id: uuid.UUID | str, actor_user_id: uuid.UUID, **fields) -> AmcPlan:
    """
    Edit a live plan; a cancelled one is read only until restored. Only the keys
    given change. THE CUSTOMER IS FIXED once the plan is made (409
    `customer_locked`). A new period or asset list re-checks double cover.
    """
    owner = fields.pop(OWNER_FIELD, None)
    plan = _get_amc_plan(plan_id)
    if plan.status == AmcPlanStatus.CANCELLED:
        raise ConflictError(
            code="amc_plan_cancelled",
            message=f"{plan.amc_no} is cancelled. Restore it to change it.",
        )
    if "customer_id" in fields and str(fields.pop("customer_id")) != str(plan.customer_id):
        raise ConflictError(
            code="customer_locked",
            message=f"{plan.amc_no} is with {plan.customer.name}; its customer cannot change.",
        )
    type_changed = (
        _set_amc_type(plan, fields["plan_type_id"]) if "plan_type_id" in fields else False
    )
    _set_amc_fields(plan, fields)
    if "asset_ids" in fields:
        assets = _amc_assets(plan.customer, fields["asset_ids"])
    else:
        assets = [link.asset for link in plan.plan_assets.select_related("asset")]
    _assert_no_double_cover(assets, plan.start_date, plan.end_date, exclude_plan_id=plan.id)
    _assert_schedules_still_fit(plan, assets)
    plan.updated_by_user_id = actor_user_id
    set_owner(plan, owner)
    plan.save()
    if "asset_ids" in fields:
        keep = {asset.id for asset in assets}
        plan.plan_assets.exclude(asset_id__in=keep).delete()
        have = set(plan.plan_assets.values_list("asset_id", flat=True))
        for asset in assets:
            if asset.id not in have:
                AmcPlanAsset.objects.create(
                    plan=plan, asset=asset, created_by_user_id=actor_user_id
                )
    # Clauses sent replace the plan's; a NEW TYPE with none sent brings its own.
    if fields.get("clauses") is not None:
        _write_plan_clauses(plan, _clean_clauses(fields["clauses"]), actor_user_id)
    elif type_changed:
        _write_plan_clauses(plan, _type_clauses(plan.plan_type), actor_user_id)
    return plan


@tenant_atomic
def cancel_amc_plan(
    *, plan_id: uuid.UUID | str, actor_user_id: uuid.UUID, reason: str = ""
) -> AmcPlan:
    """Cancel a live plan, with a reason. Its assets are then free for another plan."""
    plan = _get_amc_plan(plan_id)
    if plan.status == AmcPlanStatus.CANCELLED:
        raise ConflictError(
            code="amc_plan_cancelled", message=f"{plan.amc_no} is already cancelled."
        )
    reason = (reason or "").strip()
    if not reason:
        raise InvalidInputError(message="Say why the AMC plan is cancelled.")
    plan.status = AmcPlanStatus.CANCELLED
    plan.cancelled_at = timezone.now()
    plan.cancel_reason = reason
    plan.history = [
        *plan.history,
        _history_entry(
            actor_user_id=actor_user_id,
            to=AmcPlanStatus.CANCELLED,
            from_=AmcPlanStatus.ACTIVE,
            reason=reason,
        ),
    ]
    plan.updated_by_user_id = actor_user_id
    plan.save()
    return plan


@tenant_atomic
def restore_amc_plan(*, plan_id: uuid.UUID | str, actor_user_id: uuid.UUID) -> AmcPlan:
    """Take a cancelled plan back -- refused if another plan now covers one of its assets."""
    plan = _get_amc_plan(plan_id)
    if plan.status != AmcPlanStatus.CANCELLED:
        raise ConflictError(code="amc_plan_not_cancelled", message=f"{plan.amc_no} is live.")
    assets = list(
        Asset.all_territories.select_for_update().filter(amc_plan_links__plan=plan)
    )
    _assert_no_double_cover(assets, plan.start_date, plan.end_date, exclude_plan_id=plan.id)
    plan.status = AmcPlanStatus.ACTIVE
    plan.cancelled_at = None
    plan.cancel_reason = ""
    plan.history = [
        *plan.history,
        _history_entry(
            actor_user_id=actor_user_id, to=AmcPlanStatus.ACTIVE, from_=AmcPlanStatus.CANCELLED
        ),
    ]
    plan.updated_by_user_id = actor_user_id
    plan.save()
    return plan


@tenant_atomic
def delete_amc_plan(*, plan_id: uuid.UUID | str) -> None:
    """
    Delete a plan made by mistake -- refused while a schedule hangs off it, any
    schedule, cancelled too (Scheduled Maintenance, 2026-12-07): cancel the
    plan instead.
    """
    plan = _get_amc_plan(plan_id)
    if MaintenanceSchedule.all_territories.filter(plan=plan).exists():
        raise ConflictError(
            code="amc_plan_has_schedules",
            message=f"{plan.amc_no} has scheduled maintenance. Cancel the plan instead of "
            "deleting it.",
        )
    plan.delete()


# ============================================================================
# AMC types -- the organisation's own (DMS settings -> Masters, 2026-12-07)
# ============================================================================


def _get_amc_type(type_id: uuid.UUID | str) -> AmcPlanType:
    """
    A type this person may CHANGE (R4): one filed where they work; the owner,
    any. A shared one is read-only elsewhere, and looks missing here.
    """
    types = AmcPlanType.objects.all()
    place = item_place.get()
    if isinstance(place, ItemPlace) and not place.sees_everything:
        types = AmcPlanType.all_territories.filter(territory_id=place.territory_id)
    plan_type = types.filter(id=type_id).first()
    if plan_type is None:
        raise not_found("AMC type")
    return plan_type


def _set_amc_type_fields(plan_type: AmcPlanType, fields: dict) -> None:
    """
    Name (required), description, covers parts, shared (R4: only on the
    organisation's own). NAMES, ignoring case, as items: unique at a territory;
    a territory's type never takes a SHARED organisation type's name; and one
    is not shared under a name a territory uses.
    """
    if "name" in fields:
        plan_type.name = (fields["name"] or "").strip()[:100]
    if "description" in fields:
        plan_type.description = (fields["description"] or "").strip()[:255]
    if "covers_parts" in fields:
        plan_type.covers_parts = bool(fields["covers_parts"])
    if "shared" in fields:
        plan_type.shared = bool(fields["shared"])
    if not plan_type.name:
        raise InvalidInputError(message="Give the AMC type a name.")
    root_id = root_above(plan_type.territory_id)
    at_the_root = plan_type.territory_id == root_id
    if plan_type.shared and not at_the_root:
        raise InvalidInputError(
            message="Only the organisation's AMC types can be shared with territories."
        )
    same_name = AmcPlanType.all_territories.filter(name__iexact=plan_type.name).exclude(
        id=plan_type.id
    )
    refusal = None
    if same_name.filter(territory_id=plan_type.territory_id).exists():
        refusal = f"There is already an AMC type called {plan_type.name} at this territory."
    elif not at_the_root and same_name.filter(territory_id=root_id, shared=True).exists():
        refusal = (
            f"The organisation shares an AMC type called {plan_type.name}: use that one."
        )
    elif at_the_root and plan_type.shared and same_name.exists():
        refusal = (
            f"A territory already has an AMC type called {plan_type.name}, so it cannot be "
            "shared under that name."
        )
    if refusal:
        raise ConflictError(code="amc_type_name_taken", message=refusal)


def _write_type_clauses(plan_type: AmcPlanType, clauses: list[str], actor_user_id) -> None:
    """The type's clauses become exactly these, in this order. Plans keep their own copies."""
    AmcPlanTypeClause.objects.filter(plan_type=plan_type).delete()
    for position, text in enumerate(clauses, start=1):
        AmcPlanTypeClause.objects.create(
            plan_type=plan_type, text=text, position=position, created_by_user_id=actor_user_id
        )


@tenant_atomic
def create_amc_type(
    *, territory_id: uuid.UUID, actor_user_id: uuid.UUID, clauses=(), **fields
) -> AmcPlanType:
    """
    NEW AMC TYPE (the owner, 2026-12-07): a name, a description, whether it
    covers parts, and its clauses in order. Documents are added to it after.
    FILED AT `territory_id`, fixed; `shared` offers it everywhere (R4).
    """
    plan_type = AmcPlanType(territory_id=territory_id, created_by_user_id=actor_user_id)
    _set_amc_type_fields(plan_type, fields)
    plan_type.save()
    _write_type_clauses(plan_type, _clean_clauses(clauses), actor_user_id)
    return plan_type


@tenant_atomic
def update_amc_type(
    *, type_id: uuid.UUID | str, actor_user_id: uuid.UUID, **fields
) -> AmcPlanType:
    """
    Edit a type; only the keys given change (never its territory). `clauses` replaces its list --
    PLANS ALREADY MADE KEEP THE CLAUSES THEY WERE MADE WITH. `is_active` makes
    it offered (or not) on new plans; plans already on it keep it.
    """
    plan_type = _get_amc_type(type_id)
    _set_amc_type_fields(plan_type, fields)
    if "is_active" in fields:
        plan_type.is_active = bool(fields["is_active"])
    plan_type.updated_by_user_id = actor_user_id
    plan_type.save()
    if fields.get("clauses") is not None:
        _write_type_clauses(plan_type, _clean_clauses(fields["clauses"]), actor_user_id)
    return plan_type


@tenant_atomic
def delete_amc_type(*, type_id: uuid.UUID | str) -> None:
    """
    Delete a type made by mistake -- refused while ANY plan, quotation or sales
    order is on it (every territory's, seen or not): make it inactive instead.
    """
    plan_type = _get_amc_type(type_id)
    quotes, orders = amc_type_use().get(plan_type.id, (0, 0))
    used = [
        (AmcPlan.all_territories.filter(plan_type=plan_type).count(), "AMC plan"),
        (quotes, "quotation"),
        (orders, "sales order"),
    ]
    parts = [f"{count} {what}{'s' if count != 1 else ''}" for count, what in used if count]
    if parts:
        listed = parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"
        verb = "is" if sum(count for count, _ in used) == 1 else "are"
        raise ConflictError(
            code="amc_type_in_use",
            message=f"{listed} {verb} on {plan_type.name}, "
            "so it cannot be deleted. Make it inactive instead.",
        )
    for document in plan_type.documents.all():
        document.file.delete(save=False)
    plan_type.delete()


@tenant_atomic
def add_amc_type_document(
    *, type_id: uuid.UUID | str, actor_user_id: uuid.UUID, file, title: str = ""
) -> AmcPlanTypeDocument:
    """
    A document for a type: the file and a title (the file's name unless given).
    NOTE (Q48, open): anybody with an uploaded file's address can open it today.
    """
    plan_type = _get_amc_type(type_id)
    if not file:
        raise InvalidInputError(message="Choose the file to upload.")
    title = (title or "").strip() or getattr(file, "name", "") or "Document"
    return AmcPlanTypeDocument.objects.create(
        plan_type=plan_type, title=title[:255], file=file, created_by_user_id=actor_user_id
    )


@tenant_atomic
def delete_amc_type_document(*, type_id: uuid.UUID | str, document_id: uuid.UUID | str) -> None:
    """Take a document off a type, and its file with it."""
    plan_type = _get_amc_type(type_id)
    document = plan_type.documents.filter(id=document_id).first()
    if document is None:
        raise not_found("Document")
    document.file.delete(save=False)
    document.delete()


# ============================================================================
# Scheduled Maintenance (the owner, 2026-12-07: the AMC split, step B)
# ============================================================================

#: What New / Edit Scheduled Maintenance may set besides the plan, the asset,
#: the first visit date and the lines.
SCHEDULE_TEXT_FIELDS = ("summary", "description", "appointment_notes")
SCHEDULE_CHOICE_FIELDS = {
    "frequency": AmcFrequency,
    "work_type": RequestType,
    "priority": RequestPriority,
}
SCHEDULE_TIME_FIELDS = ("start_time", "end_time")


def maintenance_dates(schedule: MaintenanceSchedule) -> list[datetime.date]:
    """
    A SCHEDULE'S DATES, WORKED OUT, NEVER STORED (the owner, 2026-12-07): the
    first visit date, then every N months counted from it, never past its
    plan's end. A new interval, first date or plan period simply works them out
    again; the work orders already made for earlier dates stay as they are.
    """
    return amc_visit_dates(schedule.first_visit_date, schedule.plan.end_date, schedule.frequency)


def schedule_makes_visits(
    schedule: MaintenanceSchedule, today: datetime.date | None = None
) -> bool:
    """An Active schedule whose plan is live (not cancelled, not expired) on India's date."""
    return schedule.status == MaintenanceScheduleStatus.ACTIVE and amc_plan_state(
        schedule.plan, today
    ) in ("UPCOMING", "ACTIVE")


def _made_dates(schedule: MaintenanceSchedule) -> set[datetime.date]:
    """The dates that already have a work order from this schedule -- a cancelled one too."""
    return set(
        WorkOrder.all_territories.filter(schedule=schedule).values_list("scheduled_for", flat=True)
    )


def due_maintenance_dates(
    schedule: MaintenanceSchedule,
    *,
    up_to: datetime.date,
    today: datetime.date | None = None,
) -> list[datetime.date]:
    """
    THE DATES DUE AND NOT YET MADE, up to `up_to` (today plus a lead time; step
    E decides how much). None while the schedule is cancelled or its plan is
    cancelled or expired. A date that has a work order -- even a CANCELLED one,
    which is how a visit is SKIPPED -- is never offered again.
    """
    if not schedule_makes_visits(schedule, today):
        return []
    made = _made_dates(schedule)
    return [due for due in maintenance_dates(schedule) if due <= up_to and due not in made]


def next_maintenance_date(
    schedule: MaintenanceSchedule, today: datetime.date | None = None
) -> datetime.date | None:
    """The next date, today or later, with no work order yet; None when it makes no more."""
    today = today or quote_today()
    if not schedule_makes_visits(schedule, today):
        return None
    made = _made_dates(schedule)
    return next(
        (due for due in maintenance_dates(schedule) if due >= today and due not in made), None
    )


def _get_schedule(schedule_id: uuid.UUID | str) -> MaintenanceSchedule:
    """
    A schedule the person may see: inside the territory wall AND its own owner
    or creator, or its plan's, is them or below them (the manager, 2026-12-09).
    """
    schedule = MaintenanceSchedule.objects.filter(id=schedule_id).select_related("plan").first()
    if schedule is None:
        raise not_found("Scheduled maintenance")
    return schedule


def _assert_plan_makes_visits(plan: AmcPlan) -> None:
    """A schedule is made only under a live plan: not cancelled, not expired."""
    state = amc_plan_state(plan)
    if state == "CANCELLED":
        raise ConflictError(
            code="amc_plan_cancelled",
            message=f"{plan.amc_no} is cancelled, so nothing can be scheduled under it.",
        )
    if state == "EXPIRED":
        raise ConflictError(
            code="amc_plan_expired",
            message=f"{plan.amc_no} ended on {plan.end_date:%d %b %Y}, so nothing can be "
            "scheduled under it.",
        )


def _set_schedule_fields(schedule: MaintenanceSchedule, fields: dict) -> None:
    """
    The interval, the first visit date and the two templates, as given; other
    keys are ignored. THE FIRST VISIT IS INSIDE THE PLAN'S PERIOD and is the
    plan's start unless told.
    """
    for key in SCHEDULE_TEXT_FIELDS:
        if key in fields:
            setattr(schedule, key, (fields[key] or "").strip())
    for key, choices in SCHEDULE_CHOICE_FIELDS.items():
        if key in fields:
            if fields[key] not in choices.values:
                raise InvalidInputError(message=f"Unknown {key.replace('_', ' ')}: {fields[key]}.")
            setattr(schedule, key, fields[key])
    for key in SCHEDULE_TIME_FIELDS:
        if key in fields:
            setattr(schedule, key, fields[key] or None)
    if "first_visit_date" in fields:
        schedule.first_visit_date = fields["first_visit_date"] or None
    plan = schedule.plan
    if not schedule.first_visit_date:
        schedule.first_visit_date = plan.start_date
    if not schedule.frequency:
        raise InvalidInputError(message="Choose how often the asset is serviced.")
    if not schedule.summary:
        raise InvalidInputError(message="The work order template needs a summary.")
    if not plan.start_date <= schedule.first_visit_date <= plan.end_date:
        raise InvalidInputError(
            message=f"The first visit must fall inside {plan.amc_no}'s period "
            f"({plan.start_date:%d %b %Y} to {plan.end_date:%d %b %Y}).",
        )
    if schedule.start_time and schedule.end_time and schedule.end_time <= schedule.start_time:
        raise InvalidInputError(message="The appointment ends after it starts.")


def _set_owner(
    schedule: MaintenanceSchedule, *, organization, user_id, territory_id
) -> None:
    """
    THE OWNER (the owner, 2026-12-08): the daily run makes each
    visit's work order and appointment in their name, so they must be able to
    SEE what is filed at the schedule's territory -- placed there or above it,
    with an active DMS grant, or the owner (`dms_people_seeing_territory()`).
    Anybody else is refused by name, never quietly accepted.
    """
    if not user_id:
        raise InvalidInputError(message="Choose the owner.")
    people = dms_people_seeing_territory(organization=organization, territory_id=territory_id)
    if not any(str(person.user_id) == str(user_id) for person in people):
        raise InvalidInputError(
            message="The owner must be able to see this schedule's work orders: "
            "somebody placed at its territory or above it."
        )
    schedule.owner_user_id = user_id


def _write_schedule_items(schedule: MaintenanceSchedule, items, actor_user_id) -> None:
    """
    The work order template's lines become exactly `items` -- THE WORK ORDER'S
    LINE (the owner, 2026-12-07): EVERY LINE AN ITEM (active), a quantity of at
    least 1, and the description, HSN, unit, margin and tax a work order line
    takes (HSN and unit default to the item's, tax to 18%). The base price is
    the catalogue's: not kept here, locked when each work order is made.
    """
    # R3: an item new to this schedule fits its territory; lines keep theirs.
    assert_lines_fit(
        [item.get("product_id") for item in items or ()],
        schedule.territory_id,
        kept=set(
            MaintenanceScheduleItem.all_territories.filter(schedule=schedule).values_list(
                "product_id", flat=True
            )
        ),
    )
    rows = []
    for index, item in enumerate(items or ()):
        if not item.get("product_id"):
            raise InvalidInputError(message=f"Line {index + 1}: pick an item.")
        product = ProductCatalog.all_territories.filter(
            id=item["product_id"], is_active=True
        ).first()
        if product is None:
            raise InvalidInputError(
                message=f"Line {index + 1}: that item no longer exists. Pick it again."
            )
        quantity = int(item.get("quantity") or 0)
        if quantity < 1:
            raise InvalidInputError(message=f"Line {index + 1}: the quantity is at least 1.")
        rows.append(
            MaintenanceScheduleItem(
                schedule=schedule,
                product=product,
                quantity=quantity,
                description=(item.get("description") or "").strip()[:500],
                hsn_code=(item.get("hsn") or product.hsn_code)[:20],
                unit=(item.get("unit") or product.unit)[:20],
                margin=Decimal(str(item.get("margin") or 0)),
                gst_rate=Decimal(
                    str(item.get("gst_rate") if item.get("gst_rate") is not None else 18)
                ),
                created_by_user_id=actor_user_id,
            )
        )
    MaintenanceScheduleItem.all_territories.filter(schedule=schedule).delete()
    for row in rows:
        row.save()


@tenant_atomic
def create_maintenance_schedule(
    *,
    organization,
    actor_user_id: uuid.UUID,
    plan_id: uuid.UUID | str | None = None,
    asset_id: uuid.UUID | str | None = None,
    owner_user_id: uuid.UUID | str | None = None,
    items=(),
    **fields,
) -> MaintenanceSchedule:
    """
    NEW SCHEDULED MAINTENANCE (the owner, 2026-12-07): a LIVE AMC plan the
    person may see, ONE of its assets, how often, the first visit date, and the
    work order and appointment templates. It lives where its plan lives.
    THE OWNER is whoever makes it unless another is named
    (2026-12-08, `_set_owner()`).
    """
    if not plan_id:
        raise InvalidInputError(message="Choose the AMC plan.")
    plan = _get_amc_plan(plan_id)
    _assert_plan_makes_visits(plan)
    link = (
        AmcPlanAsset.all_territories.filter(plan=plan, asset_id=asset_id).select_related("asset")
        .first()
        if asset_id
        else None
    )
    if link is None:
        raise InvalidInputError(message=f"Pick one of the assets {plan.amc_no} covers.")
    schedule = MaintenanceSchedule(plan=plan, asset=link.asset, created_by_user_id=actor_user_id)
    _set_schedule_fields(schedule, fields)
    _set_owner(
        schedule,
        organization=organization,
        user_id=owner_user_id or actor_user_id,
        territory_id=plan.territory_id,
    )
    schedule.sm_no = next_number(MaintenanceSchedule, "sm_no", "SM", plan.territory_id)
    schedule.history = [
        _history_entry(actor_user_id=actor_user_id, to=MaintenanceScheduleStatus.ACTIVE)
    ]
    schedule.save()
    _write_schedule_items(schedule, items, actor_user_id)
    return schedule


@tenant_atomic
def update_maintenance_schedule(
    *,
    schedule_id: uuid.UUID | str,
    actor_user_id: uuid.UUID,
    organization=None,
    **fields,
) -> MaintenanceSchedule:
    """
    Edit an Active schedule; a cancelled one is read only until restored. Only
    the keys given change. THE PLAN AND THE ASSET ARE FIXED once made (409
    `plan_locked` / `asset_locked`). Its dates are simply worked out again. A
    new OWNER makes every LATER visit in their name; work orders
    already made keep theirs.
    """
    schedule = _get_schedule(schedule_id)
    if schedule.status == MaintenanceScheduleStatus.CANCELLED:
        raise ConflictError(
            code="schedule_cancelled",
            message=f"{schedule.sm_no} is cancelled. Restore it to change it.",
        )
    if "plan_id" in fields and str(fields.pop("plan_id")) != str(schedule.plan_id):
        raise ConflictError(
            code="plan_locked",
            message=f"{schedule.sm_no} is under {schedule.plan.amc_no}; its plan cannot change.",
        )
    if "asset_id" in fields and str(fields.pop("asset_id")) != str(schedule.asset_id):
        raise ConflictError(
            code="asset_locked",
            message=f"{schedule.sm_no} is for {schedule.asset.name}; its asset cannot change.",
        )
    _set_schedule_fields(schedule, fields)
    if "owner_user_id" in fields and str(fields["owner_user_id"]) != str(
        schedule.owner_user_id
    ):
        if organization is None:
            raise TypeError("A new owner is checked against the organisation.")
        _set_owner(
            schedule,
            organization=organization,
            user_id=fields["owner_user_id"],
            territory_id=schedule.territory_id,
        )
    schedule.updated_by_user_id = actor_user_id
    schedule.save()
    if "items" in fields:
        _write_schedule_items(schedule, fields["items"], actor_user_id)
    return schedule


@tenant_atomic
def cancel_maintenance_schedule(
    *, schedule_id: uuid.UUID | str, actor_user_id: uuid.UUID, reason: str = ""
) -> MaintenanceSchedule:
    """Cancel an Active schedule, with a reason: it makes no more visits; work made stays."""
    schedule = _get_schedule(schedule_id)
    if schedule.status == MaintenanceScheduleStatus.CANCELLED:
        raise ConflictError(
            code="schedule_cancelled", message=f"{schedule.sm_no} is already cancelled."
        )
    reason = (reason or "").strip()
    if not reason:
        raise InvalidInputError(message="Say why the scheduled maintenance is cancelled.")
    schedule.status = MaintenanceScheduleStatus.CANCELLED
    schedule.cancelled_at = timezone.now()
    schedule.cancel_reason = reason
    schedule.history = [
        *schedule.history,
        _history_entry(
            actor_user_id=actor_user_id,
            to=MaintenanceScheduleStatus.CANCELLED,
            from_=MaintenanceScheduleStatus.ACTIVE,
            reason=reason,
        ),
    ]
    schedule.updated_by_user_id = actor_user_id
    schedule.save()
    return schedule


@tenant_atomic
def restore_maintenance_schedule(
    *, schedule_id: uuid.UUID | str, actor_user_id: uuid.UUID
) -> MaintenanceSchedule:
    """Take a cancelled schedule back -- refused while its plan is cancelled (restore it first)."""
    schedule = _get_schedule(schedule_id)
    if schedule.status != MaintenanceScheduleStatus.CANCELLED:
        raise ConflictError(code="schedule_not_cancelled", message=f"{schedule.sm_no} is active.")
    if schedule.plan.status == AmcPlanStatus.CANCELLED:
        raise ConflictError(
            code="amc_plan_cancelled",
            message=f"{schedule.plan.amc_no} is cancelled. Restore the plan first.",
        )
    schedule.status = MaintenanceScheduleStatus.ACTIVE
    schedule.cancelled_at = None
    schedule.cancel_reason = ""
    schedule.history = [
        *schedule.history,
        _history_entry(
            actor_user_id=actor_user_id,
            to=MaintenanceScheduleStatus.ACTIVE,
            from_=MaintenanceScheduleStatus.CANCELLED,
        ),
    ]
    schedule.updated_by_user_id = actor_user_id
    schedule.save()
    return schedule


@tenant_atomic
def delete_maintenance_schedule(*, schedule_id: uuid.UUID | str) -> None:
    """
    Delete a schedule made by mistake -- refused once it has made a work order
    (cancel it instead), so a visit never loses the schedule it came from.
    """
    schedule = _get_schedule(schedule_id)
    if WorkOrder.all_territories.filter(schedule=schedule).exists():
        raise ConflictError(
            code="schedule_has_work_orders",
            message=f"{schedule.sm_no} has made work orders. Cancel it instead of deleting it.",
        )
    schedule.delete()


# ----------------------------------------------------------------------------
# THE DAILY RUN (the owner, 2026-12-08: step F, answering Q121): a Linux
# (systemd) timer starts `manage.py make_due_maintenance` at 00:30 India time.
# ----------------------------------------------------------------------------

#: A visit's work order and appointment are made this many days BEFORE its
#: date (the owner, 2026-12-08: "2 days prior to the visit date").
MAINTENANCE_LEAD_DAYS = 2


@dataclass
class MaintenanceRun:
    """What one organisation's run did: visits made, and visits it could not make."""

    made: list[tuple[str, datetime.date, str]] = field(default_factory=list)
    skipped: list[tuple[str, datetime.date, str]] = field(default_factory=list)


def _service_line_ids(work_order: WorkOrder) -> list[str]:
    return [
        str(line_id)
        for line_id in WorkOrderItem.all_territories.filter(
            work_order=work_order, line_type=WorkOrderLineType.SERVICE
        ).values_list("id", flat=True)
    ]


@tenant_atomic
def make_maintenance_visit(
    *,
    organization,
    schedule_id: uuid.UUID | str,
    visit_date: datetime.date,
    today: datetime.date | None = None,
) -> WorkOrder:
    """
    ONE VISIT BECOMES REAL (Scheduled Maintenance, step E/F): its WORK ORDER,
    from the template -- the plan's customer, the schedule's asset (and its
    address), summary, type, priority, description and lines (priced from the
    catalogue NOW), preferred and due date the visit's -- and an UNASSIGNED
    APPOINTMENT on the visit's date at the template's times, booking every
    service line. Filed where the schedule lives, IN THE OWNER'S
    NAME (2026-12-08), so they and everybody above them on the chart see it.

    Refused (and so skipped by the run, never half made -- one transaction):
    a date not due (made already, or not one of its dates); a date in the PAST
    (missed: a person decides, Q122); a schedule with nobody responsible, or
    whose owner can no longer see its territory (they left or
    moved: Edit names another); and whatever the work order's own rules refuse
    (an item made inactive, a closed territory).

    No appointment when the template cannot make one -- no times, or no
    service line -- and the work order's history says why.
    """
    today = today or quote_today()
    schedule = (
        MaintenanceSchedule.all_territories.select_for_update()
        .select_related("plan", "asset")
        .get(id=schedule_id)
    )
    if visit_date < today:
        raise ConflictError(
            code="visit_missed",
            message=f"{schedule.sm_no}'s visit on {visit_date:%d %b %Y} has passed; "
            "it is not made automatically.",
        )
    if visit_date not in due_maintenance_dates(schedule, up_to=visit_date, today=today):
        raise ConflictError(
            code="visit_not_due",
            message=f"{schedule.sm_no} has no visit to make on {visit_date:%d %b %Y}.",
        )
    return _make_visit(
        organization=organization,
        schedule=schedule,
        visit_date=visit_date,
        on_date=visit_date,
        reason=f"Made automatically by {schedule.sm_no} for the visit on {visit_date:%d %b %Y}.",
        recorded_by=None,
    )


def _make_visit(
    *,
    organization,
    schedule: MaintenanceSchedule,
    visit_date: datetime.date,
    on_date: datetime.date,
    reason: str,
    recorded_by,
) -> WorkOrder:
    """
    THE MAKING, shared by the daily run and "Make it now" (2026-12-08): the
    work order for `visit_date` (which visit it is) dated `on_date` (when it
    happens -- the same date for the run, the date picked for a missed one),
    and its unassigned appointment on `on_date`, both IN THE RESPONSIBLE
    PERSON'S NAME. Their first history line says `reason`, recorded as by
    `recorded_by` (whoever clicked; the owner for the run).
    """
    actor = schedule.owner_user_id
    seeing = dms_people_seeing_territory(
        organization=organization, territory_id=schedule.territory_id
    )
    if not actor or not any(str(p.user_id) == str(actor) for p in seeing):
        raise ConflictError(
            code="owner_cannot_see",
            message=f"{schedule.sm_no}'s owner can no longer see its work orders. "
            "Edit the schedule and name another.",
        )

    lines = [
        {
            "product_id": line.product_id,
            "quantity": line.quantity,
            "description": line.description,
            "hsn": line.hsn_code,
            "unit": line.unit,
            "margin": line.margin,
            "gst_rate": line.gst_rate,
        }
        for line in MaintenanceScheduleItem.all_territories.filter(schedule=schedule)
    ]
    work_order = create_work_order(
        territory_id=schedule.territory_id,
        actor_user_id=actor,
        customer_id=schedule.plan.customer_id,
        asset_ids=[schedule.asset_id],
        items=lines,
        summary=schedule.summary,
        description=schedule.description,
        work_type=schedule.work_type,
        priority=schedule.priority,
        preferred_date=on_date,
        due_date=on_date,
    )
    by = recorded_by or actor
    work_order.schedule = schedule
    work_order.scheduled_for = visit_date
    work_order.history = [_history_entry(actor_user_id=by, to=WorkOrderStatus.NEW, reason=reason)]

    services_booked = _service_line_ids(work_order)
    if not (schedule.start_time and schedule.end_time):
        why = "the schedule's appointment template has no start and end time"
    elif not services_booked:
        why = "the work order has no service to book (parts only)"
    else:
        why = ""
    if why:
        work_order.history = [
            *work_order.history,
            _history_entry(
                actor_user_id=actor,
                to=WorkOrderStatus.NEW,
                from_=WorkOrderStatus.NEW,
                reason=f"No appointment made: {why}.",
            ),
        ]
    work_order.save()

    if not why:
        appointment = create_appointment(
            organization=organization,
            work_order_id=work_order.id,
            actor_user_id=actor,
            technician_user_id=None,
            line_ids=services_booked,
            notes=schedule.appointment_notes,
            scheduled_date=on_date,
            start_time=schedule.start_time,
            end_time=schedule.end_time,
        )
        appointment.history = [
            _history_entry(actor_user_id=by, to=AppointmentStatus.SCHEDULED, reason=reason)
        ]
        appointment.save(update_fields=["history"])
    return work_order


# ----------------------------------------------------------------------------
# MISSED VISITS: MAKE IT NOW, SKIP, UNDO SKIP (the owner, 2026-12-08, Q122)
# ----------------------------------------------------------------------------


def skipped_dates(schedule: MaintenanceSchedule) -> set[datetime.date]:
    """The dates skipped on purpose."""
    return {datetime.date.fromisoformat(entry["date"]) for entry in schedule.skipped_visits}


def missed_maintenance_dates(
    schedule: MaintenanceSchedule, today: datetime.date | None = None
) -> list[datetime.date]:
    """
    THE MISSED VISITS: dates that have PASSED with no work order and were not
    skipped, while the schedule makes visits (Active, plan live). The daily
    run never makes these; a person makes one late or skips it.
    """
    today = today or quote_today()
    if not schedule_makes_visits(schedule, today):
        return []
    made = _made_dates(schedule)
    skipped = skipped_dates(schedule)
    return [
        due
        for due in maintenance_dates(schedule)
        if due < today and due not in made and due not in skipped
    ]


def _locked_schedule(schedule_id) -> MaintenanceSchedule:
    """A schedule the person may see, locked for a change to its visits."""
    seen = _get_schedule(schedule_id)
    return (
        MaintenanceSchedule.all_territories.select_for_update()
        .select_related("plan", "asset")
        .get(id=seen.id)
    )


def _assert_missed(schedule: MaintenanceSchedule, visit_date: datetime.date) -> None:
    if schedule.status == MaintenanceScheduleStatus.CANCELLED:
        raise ConflictError(
            code="schedule_cancelled",
            message=f"{schedule.sm_no} is cancelled. Restore it first.",
        )
    if visit_date not in missed_maintenance_dates(schedule):
        raise ConflictError(
            code="visit_not_missed",
            message=f"{schedule.sm_no} has no missed visit on {visit_date:%d %b %Y}.",
        )


def _visit_event(
    schedule: MaintenanceSchedule, *, actor_user_id, event: str, reason: str
) -> None:
    """A line in the schedule's history about one of its visits (its status unchanged)."""
    entry = _history_entry(
        actor_user_id=actor_user_id, to=schedule.status, from_=schedule.status, reason=reason
    )
    entry["event"] = event
    schedule.history = [*schedule.history, entry]


@tenant_atomic
def make_missed_visit(
    *,
    organization,
    schedule_id: uuid.UUID | str,
    visit_date: datetime.date,
    on_date: datetime.date | None,
    actor_user_id: uuid.UUID,
) -> WorkOrder:
    """
    MAKE IT NOW (the owner, 2026-12-08): a MISSED visit gets its work order and
    unassigned appointment late, dated `on_date` -- today or later, picked by
    the person -- still counted as the visit of `visit_date`. In the
    OWNER'S name, like every visit of the schedule (the owner's
    choice); the history records who clicked. Refused for a date that is not
    missed (made, skipped, not passed, not one of its dates), a cancelled
    schedule, and whatever the daily run refuses (its owner can no
    longer see it, an inactive item, a closed territory).
    """
    schedule = _locked_schedule(schedule_id)
    _assert_missed(schedule, visit_date)
    if on_date is None or on_date < quote_today():
        raise InvalidInputError(message="Pick when the visit will happen: today or later.")
    work_order = _make_visit(
        organization=organization,
        schedule=schedule,
        visit_date=visit_date,
        on_date=on_date,
        reason=f"Made late for {schedule.sm_no}'s missed visit of {visit_date:%d %b %Y}.",
        recorded_by=actor_user_id,
    )
    _visit_event(
        schedule,
        actor_user_id=actor_user_id,
        event="visit_made_late",
        reason=f"Missed visit of {visit_date:%d %b %Y} made for {on_date:%d %b %Y}: "
        f"{work_order.wo_no}.",
    )
    schedule.updated_by_user_id = actor_user_id
    schedule.save(update_fields=["history", "updated_by_user_id", "updated_at"])
    return work_order


@tenant_atomic
def skip_missed_visit(
    *,
    schedule_id: uuid.UUID | str,
    visit_date: datetime.date,
    reason: str,
    actor_user_id: uuid.UUID,
) -> MaintenanceSchedule:
    """
    SKIP (the owner, 2026-12-08): a MISSED visit will not happen -- WHY is
    required. Nothing is made; the date is never missed again. Undo skip takes
    it back.
    """
    schedule = _locked_schedule(schedule_id)
    _assert_missed(schedule, visit_date)
    reason = (reason or "").strip()
    if not reason:
        raise InvalidInputError(message="Say why the visit is skipped.")
    schedule.skipped_visits = [
        *schedule.skipped_visits,
        {
            "date": visit_date.isoformat(),
            "reason": reason,
            "by": str(actor_user_id),
            "at": timezone.now().isoformat(),
        },
    ]
    _visit_event(
        schedule,
        actor_user_id=actor_user_id,
        event="visit_skipped",
        reason=f"Visit of {visit_date:%d %b %Y} skipped: {reason}",
    )
    schedule.updated_by_user_id = actor_user_id
    schedule.save(update_fields=["skipped_visits", "history", "updated_by_user_id", "updated_at"])
    return schedule


@tenant_atomic
def undo_skipped_visit(
    *,
    schedule_id: uuid.UUID | str,
    visit_date: datetime.date,
    actor_user_id: uuid.UUID,
) -> MaintenanceSchedule:
    """UNDO SKIP (the owner, 2026-12-08): a skipped visit is missed again."""
    schedule = _locked_schedule(schedule_id)
    if schedule.status == MaintenanceScheduleStatus.CANCELLED:
        raise ConflictError(
            code="schedule_cancelled",
            message=f"{schedule.sm_no} is cancelled. Restore it first.",
        )
    if visit_date not in skipped_dates(schedule):
        raise ConflictError(
            code="visit_not_skipped",
            message=f"{schedule.sm_no}'s visit of {visit_date:%d %b %Y} is not skipped.",
        )
    schedule.skipped_visits = [
        entry for entry in schedule.skipped_visits if entry["date"] != visit_date.isoformat()
    ]
    _visit_event(
        schedule,
        actor_user_id=actor_user_id,
        event="skip_undone",
        reason=f"Skip of the visit of {visit_date:%d %b %Y} taken back; it is missed again.",
    )
    schedule.updated_by_user_id = actor_user_id
    schedule.save(update_fields=["skipped_visits", "history", "updated_by_user_id", "updated_at"])
    return schedule


def closed_territory_ids(organization) -> frozenset:
    """
    The organisation's CLOSED DMS territories, whose records are read only (C63)
    -- for code that runs outside `TenantAPIView`, which sets this per request:
    the daily run, and the public sign link.
    """
    from core.organizations.models import Territory, UnitStatus

    return frozenset(
        Territory.objects.of(organization)
        .filter(status=UnitStatus.DISABLED)
        .values_list("pk", flat=True)
    )


def make_due_maintenance(
    *,
    organization,
    today: datetime.date | None = None,
    lead_days: int = MAINTENANCE_LEAD_DAYS,
    dry_run: bool = False,
) -> MaintenanceRun:
    """
    THE DAILY RUN for one organisation (the owner, 2026-12-08): every visit of
    every live schedule dated from TODAY to `lead_days` ahead that has no work
    order yet is made (`make_maintenance_visit()`) -- so a visit on the 10th is
    made on the 8th, and a run that missed a day catches up while the date is
    still ahead. A date already PASSED is never made here: it is MISSED and a
    person decides (Q122).

    EACH VISIT ON ITS OWN: one that cannot be made is SKIPPED, logged with why,
    and the rest still run; the next day's run tries again while the date is
    ahead. Safe to run twice -- a made date is never offered again.

    A SYSTEM RUN, so it sees every territory and every person's records, on
    purpose; and a CLOSED territory's records stay read only here too (C63).
    The caller binds the organisation's database (`current_tenant_db`).
    `dry_run` lists what would be made (`made` with no work order number) and
    makes nothing.
    """

    today = today or quote_today()
    up_to = today + datetime.timedelta(days=lead_days)
    report = MaintenanceRun()
    token = closed_territories.set(closed_territory_ids(organization))
    try:
        with territory_scope(None), people_scope(None):
            schedules = MaintenanceSchedule.all_territories.filter(
                status=MaintenanceScheduleStatus.ACTIVE
            ).select_related("plan")
            for schedule in schedules:
                for visit in due_maintenance_dates(schedule, up_to=up_to, today=today):
                    if visit < today:
                        continue  # missed: shown on the schedule, a person decides
                    if dry_run:
                        report.made.append((schedule.sm_no, visit, ""))
                        continue
                    try:
                        work_order = make_maintenance_visit(
                            organization=organization,
                            schedule_id=schedule.id,
                            visit_date=visit,
                            today=today,
                        )
                    except Exception as error:  # one visit never stops the rest
                        reason = getattr(error, "message", "") or str(error) or type(error).__name__
                        report.skipped.append((schedule.sm_no, visit, reason))
                        logger.warning(
                            "maintenance_visit_skipped",
                            extra={
                                "organization": organization.slug,
                                "schedule": schedule.sm_no,
                                "visit_date": visit.isoformat(),
                                "reason": reason,
                            },
                            exc_info=not isinstance(error, DomainError),
                        )
                        continue
                    report.made.append((schedule.sm_no, visit, work_order.wo_no))
    finally:
        closed_territories.reset(token)
    return report


@tenant_atomic
def update_site_profile(
    *,
    site_id: uuid.UUID,
    **kwargs
) -> SiteServiceProfile:
    site = ConfirmedSite.objects.filter(id=site_id).first()
    if not site:
        raise not_found("Site")

    profile, _ = SiteServiceProfile.objects.get_or_create(site=site)

    for key, value in kwargs.items():
        if hasattr(profile, key):
            setattr(profile, key, value)

    profile.save()
    return profile


# ---- Visits ----------------------------------------------------------------
#
# A visit belongs to its SITE'S unit, never to whoever books it: an
# organisation admin scheduling a dealer's site books the dealer's visit,
# which the dealer can then see and staff. (It used to take the booker's unit,
# filing every org-booked visit under the head office.)

#: A visit in one of these is finished; it can no longer be edited, cancelled
#: or given a report.
CLOSED_VISIT_STATUSES = ("COMPLETED", "CANCELLED")


def _assignable_or_raise(*, organization, site: ConfirmedSite, user_id: uuid.UUID) -> str:
    """The person's display name, if they may be given work on this site."""
    for person in dms_people_for_territory(
        organization=organization, territory_id=site.territory_id
    ):
        if str(person.user_id) == str(user_id):
            return person.name
    raise InvalidInputError(
        "That person cannot be assigned to this site.",
        field_errors=[
            FieldError(
                field="technician_user_id",
                code="not_assignable",
                detail="Choose someone from this site's own dealership (or the "
                "organisation, for its own sites) who has access to DMS.",
            )
        ],
    )


def _apply_assignment(schedule, *, organization, site, technician_user_id, actor_user_id) -> None:
    if not technician_user_id:
        schedule.technician_user_id = None
        schedule.technician_display_name = ""
        schedule.assigned_by_user_id = None
        schedule.assigned_at = None
        return
    if str(schedule.technician_user_id) == str(technician_user_id):
        return  # unchanged: keep who assigned it and when
    schedule.technician_display_name = _assignable_or_raise(
        organization=organization, site=site, user_id=technician_user_id
    )
    schedule.technician_user_id = technician_user_id
    schedule.assigned_by_user_id = actor_user_id
    schedule.assigned_at = timezone.now()


def _get_visit(schedule_id: uuid.UUID) -> ServiceSchedule:
    schedule = ServiceSchedule.objects.select_related("site").filter(id=schedule_id).first()
    if not schedule:
        raise not_found("Visit")
    return schedule


def _refuse_if_closed(schedule: ServiceSchedule, action: str) -> None:
    if schedule.status in CLOSED_VISIT_STATUSES:
        raise ConflictError(
            code="visit_closed",
            message=(
                f"This visit is {schedule.get_status_display().lower()} and cannot be {action}."
            ),
        )


@tenant_atomic
def create_schedule(
    *,
    organization,
    site_id: uuid.UUID,
    actor_user_id: uuid.UUID | None = None,
    technician_user_id: uuid.UUID | None = None,
    **kwargs,
) -> ServiceSchedule:
    site = ConfirmedSite.objects.filter(id=site_id).first()
    if not site:
        raise not_found("Site")

    # A visit booked while the site has a confirmed AMC belongs to that contract.
    #
    # AND NO AMC, NO VISIT: maintenance is what an AMC buys. A site whose AMC
    # is not confirmed cannot be scheduled -- the Scheduled Services screen
    # does not list it, and this refuses a request that bypasses the screen.
    # The site's confirmed AMC sales orders, latest contract first (2026-11-28).
    active_amc = confirmed_amc_quotes(site_id=site.id).first()
    if active_amc is None:
        raise ConflictError(
            code="no_active_amc",
            message="This site has no confirmed AMC. Confirm an AMC sales order for it first.",
        )
    if not kwargs.get("amc_quote_id"):
        kwargs["amc_quote_id"] = active_amc.id

    schedule = ServiceSchedule(
        territory_id=site.territory_id,
        site=site,
        created_by_user_id=actor_user_id,
        **kwargs,
    )
    _apply_assignment(
        schedule,
        organization=organization,
        site=site,
        technician_user_id=technician_user_id,
        actor_user_id=actor_user_id,
    )
    schedule.save()
    return schedule


#: What a PATCH may change. Status is not here: it moves only through
#: cancel_visit and the visit's service report.
_EDITABLE_VISIT_FIELDS = ("service_type", "scheduled_date", "scheduled_time", "notes")


@tenant_atomic
def update_schedule(
    *,
    organization,
    schedule_id: uuid.UUID,
    actor_user_id: uuid.UUID | None = None,
    **kwargs,
) -> ServiceSchedule:
    schedule = _get_visit(schedule_id)
    _refuse_if_closed(schedule, "edited")

    for key in _EDITABLE_VISIT_FIELDS:
        if key in kwargs:
            setattr(schedule, key, kwargs[key])
    if "technician_user_id" in kwargs:
        _apply_assignment(
            schedule,
            organization=organization,
            site=schedule.site,
            technician_user_id=kwargs["technician_user_id"],
            actor_user_id=actor_user_id,
        )
    schedule.updated_by_user_id = actor_user_id
    schedule.save()
    return schedule


def _log(schedule: ServiceSchedule, event: str, actor_user_id, **details) -> None:
    """Add one line to the visit's history. Dates are written as ISO strings."""
    entry = {"event": event, "at": timezone.now().isoformat(), "by": str(actor_user_id or "")}
    entry.update({k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in details.items()})
    schedule.history = [*(schedule.history or []), entry]


@tenant_atomic
def cancel_visit(
    *, schedule_id: uuid.UUID, reason: str, actor_user_id: uuid.UUID
) -> ServiceSchedule:
    """
    Call a visit off, saying why. It can be rescheduled later (in place), so
    the cancellation is also written to its history.

    NOT ONCE A REPORT IS FILED for it: that work happened. Delete the report
    first if it was filed by mistake.
    """
    schedule = _get_visit(schedule_id)
    _refuse_if_closed(schedule, "cancelled")
    if ServiceReport.objects.filter(schedule_id=schedule.id).exists():
        raise ConflictError(
            code="visit_has_report",
            message="This visit already has a service report, so it cannot be cancelled.",
        )
    if not (reason or "").strip():
        raise InvalidInputError(
            "Give a reason for cancelling.",
            field_errors=[FieldError(field="reason", code="required", detail="Give a reason.")],
        )
    schedule.status = ScheduleStatus.CANCELLED
    schedule.cancelled_at = timezone.now()
    schedule.cancel_reason = reason.strip()
    schedule.updated_by_user_id = actor_user_id
    _log(schedule, "cancelled", actor_user_id, date=schedule.scheduled_date, reason=reason.strip())
    schedule.save(
        update_fields=[
            "status", "cancelled_at", "cancel_reason", "history", "updated_by_user_id", "updated_at"
        ]
    )
    return schedule


_UNCHANGED = object()


@tenant_atomic
def reschedule_visit(
    *,
    organization,
    schedule_id: uuid.UUID,
    scheduled_date,
    actor_user_id: uuid.UUID,
    scheduled_time=_UNCHANGED,
    technician_user_id=_UNCHANGED,
) -> ServiceSchedule:
    """
    Put a CANCELLED visit back on the schedule, on a new date -- the same
    visit, not a new one. Its cancellation stays in `history`.

    The site must still be under a confirmed AMC: no AMC, no visit.
    """
    schedule = _get_visit(schedule_id)
    if schedule.status != ScheduleStatus.CANCELLED:
        raise ConflictError(
            code="not_cancelled",
            message="Only a cancelled visit can be rescheduled. Edit this one's date instead.",
        )
    if not confirmed_amc_quotes(site_id=schedule.site_id).exists():
        raise ConflictError(
            code="no_active_amc",
            message="This site no longer has a confirmed AMC, so the visit cannot be rescheduled.",
        )

    old_date = schedule.scheduled_date
    schedule.scheduled_date = scheduled_date
    if scheduled_time is not _UNCHANGED:
        schedule.scheduled_time = scheduled_time
    if technician_user_id is not _UNCHANGED:
        _apply_assignment(
            schedule,
            organization=organization,
            site=schedule.site,
            technician_user_id=technician_user_id,
            actor_user_id=actor_user_id,
        )
    schedule.status = ScheduleStatus.SCHEDULED
    schedule.cancelled_at = None
    schedule.cancel_reason = ""
    schedule.started_at = None
    schedule.completed_at = None
    schedule.updated_by_user_id = actor_user_id
    _log(schedule, "rescheduled", actor_user_id, from_date=old_date, to_date=scheduled_date)
    schedule.save()
    return schedule


def _sync_visit_from_report(report: ServiceReport) -> None:
    """
    THE ONE PLACE A REPORT MOVES ITS VISIT. Called after every report write --
    filed, edited, signed in the form, signed through the public link.

    Signed by the client -> the visit is COMPLETED, and the site's "last
    serviced" moves forward so the next service date follows. Not yet signed
    -> the visit is IN_PROGRESS: the work is done, the proof is not.
    """
    if report.schedule_id is None:
        return
    visit = ServiceSchedule.objects.filter(id=report.schedule_id).first()
    if visit is None or visit.status == ScheduleStatus.CANCELLED:
        return

    now = timezone.now()
    if report.status == ReportStatus.COMPLETED:
        visit.status = ScheduleStatus.COMPLETED
        visit.completed_at = report.client_signed_at or now
        visit.started_at = visit.started_at or visit.completed_at
        profile, _ = SiteServiceProfile.objects.get_or_create(
            site_id=visit.site_id, defaults={"territory_id": visit.territory_id}
        )
        if profile.last_serviced_date is None or report.service_date > profile.last_serviced_date:
            profile.last_serviced_date = report.service_date
            profile.save(update_fields=["last_serviced_date", "updated_at"])
    else:
        visit.status = ScheduleStatus.IN_PROGRESS
        visit.started_at = visit.started_at or now
        visit.completed_at = None
    visit.save(update_fields=["status", "started_at", "completed_at", "updated_at"])


def _attach_report_to_visit(report: ServiceReport, schedule_id, site: ConfirmedSite) -> None:
    """Validate the visit a new report is filed for, and take its technician."""
    visit = ServiceSchedule.objects.filter(id=schedule_id).first()
    if visit is None:
        raise not_found("Visit")
    if visit.site_id != site.id:
        raise InvalidInputError(
            "That visit belongs to a different site.",
            field_errors=[
                FieldError(
                    field="schedule_id", code="wrong_site", detail="That visit is for another site."
                )
            ],
        )
    _refuse_if_closed(visit, "reported on")
    if ServiceReport.objects.filter(schedule_id=visit.id).exists():
        raise ConflictError(
            code="visit_has_report",
            message="This visit already has a service report. Open and edit that one instead.",
        )
    report.schedule = visit
    if visit.technician_user_id and not report.technician_user_id:
        report.technician_user_id = visit.technician_user_id
        report.technician_display_name = (
            report.technician_display_name or visit.technician_display_name
        )


#: Visits that have not happened yet. Deleting an AMC cancels these; visits that
#: already happened (completed, missed, cancelled) stay as history.
UPCOMING_VISIT_STATUSES = (ScheduleStatus.SCHEDULED, ScheduleStatus.IN_PROGRESS)


def schedule_dependencies(*, schedule_id: uuid.UUID) -> dict:
    """What deleting this visit would affect --- shown to the user before they confirm."""
    schedule = ServiceSchedule.objects.filter(id=schedule_id).first()
    if not schedule:
        raise not_found("Schedule")
    return {
        "service_reports": ServiceReport.objects.filter(schedule=schedule).count(),
    }


@tenant_atomic
def delete_schedule(*, schedule_id: uuid.UUID, confirmed: bool = False) -> None:
    """
    Delete a visit. Its service reports are KEPT --- they are signed customer
    records and stay under the site's Service Reports, just no longer tied to
    this visit (the FK is SET_NULL). If it has any, the caller must have shown
    that to the user and passed `confirmed=True`.
    """
    schedule = ServiceSchedule.objects.filter(id=schedule_id).first()
    if not schedule:
        raise not_found("Schedule")
    if schedule_dependencies(schedule_id=schedule_id)["service_reports"] and not confirmed:
        raise ConflictError(
            code="has_dependents",
            message="This visit has service reports. Confirm to delete it; the reports are kept.",
        )
    schedule.delete()


@tenant_atomic
def cancel_scheduled_visits_for_unconfirmed_amc(
    *, quote_id: uuid.UUID, actor_user_id: uuid.UUID | None
) -> int:
    """
    The AMC these visits were booked under was unconfirmed: call off the ones
    that have not happened, saying why. They stay as cancelled visits with the
    reason in their history (not deleted), and can be rescheduled once the site
    has a confirmed AMC again. Idempotent --- a second run finds none scheduled.
    """
    reason = "AMC unconfirmed"
    count = 0
    for schedule in ServiceSchedule.objects.select_for_update().filter(
        amc_quote_id=quote_id, status=ScheduleStatus.SCHEDULED
    ):
        schedule.status = ScheduleStatus.CANCELLED
        schedule.cancelled_at = timezone.now()
        schedule.cancel_reason = reason
        schedule.updated_by_user_id = actor_user_id
        _log(schedule, "cancelled", actor_user_id, date=schedule.scheduled_date, reason=reason)
        schedule.save(
            update_fields=[
                "status", "cancelled_at", "cancel_reason", "history", "updated_by_user_id",
                "updated_at",
            ]
        )
        count += 1
    return count


@tenant_atomic
def cancel_upcoming_visits_for_amc_quote(*, quote_id: uuid.UUID) -> int:
    """Delete the visits an AMC quote booked that have not happened yet."""
    upcoming = ServiceSchedule.objects.filter(
        amc_quote_id=quote_id, status__in=UPCOMING_VISIT_STATUSES
    )
    count = upcoming.count()
    upcoming.delete()
    return count


@tenant_atomic
def create_service_report(
    *,
    site_id: uuid.UUID,
    service_person_signature: str | None = None,
    client_signature: str | None = None,
    files: list | None = None,
    **kwargs
) -> ServiceReport:
    site = ConfirmedSite.objects.filter(id=site_id).first()
    if not site:
        raise not_found("Site")
    schedule_id = kwargs.pop("schedule_id", None) or None
    kwargs.pop("schedule", None)
    # A report lives where its SITE lives (`home_follows`), whoever files it:
    # a territory the caller supplies is ignored, never doubled (merge, 2026-11-23).
    kwargs.pop("territory_id", None)

    # NOT A SECRET, so S311 does not apply: this is a human-facing
    # reference number, not a token.
    #
    # THE REAL PROBLEM WITH THIS LINE is that 9,000 possible values collide
    # long before they run out -- a 50% chance of a duplicate after a few
    # dozen reports -- and the column has no uniqueness constraint.
    # Reference numbering is Q31, still open.
    report_code = f"SR/{random.randint(1000, 9999)}"  # noqa: S311

    # The site's unit, not the filer's (see "Visits" above).
    report = ServiceReport(
        territory_id=site.territory_id,
        site=site,
        report_code=report_code,
        **kwargs
    )
    if schedule_id:
        _attach_report_to_visit(report, schedule_id, site)

    if service_person_signature:
        f = _decode_base64_signature(service_person_signature, "tech_sig")
        if f:
            report.service_person_signature = f

    if client_signature:
        f = _decode_base64_signature(client_signature, "client_sig")
        if f:
            report.client_signature = f
            report.client_signed_at = timezone.now()
            report.status = ReportStatus.COMPLETED
        else:
            report.status = ReportStatus.AWAITING_CLIENT_SIGN
    else:
        report.status = ReportStatus.AWAITING_CLIENT_SIGN

    report.save()
    _sync_visit_from_report(report)

    if files:
        for file in files:
            ReportAttachment.objects.create(
                territory_id=report.territory_id,
                service_report=report,
                file=file,
                file_name=file.name,
                file_size=file.size,
                file_type=file.content_type
            )

    return report


@tenant_atomic
def update_service_report(
    *,
    report_id: uuid.UUID,
    service_person_signature: str | None = None,
    client_signature: str | None = None,
    files: list | None = None,
    **kwargs
) -> ServiceReport:
    report = ServiceReport.objects.filter(id=report_id).first()
    if not report:
        raise not_found("Service Report")
    # Which visit and site a report belongs to is fixed once it is filed.
    for fixed in ("schedule", "schedule_id", "site", "site_id", "territory_id"):
        kwargs.pop(fixed, None)

    for key, value in kwargs.items():
        if hasattr(report, key):
            setattr(report, key, value)

    if service_person_signature:
        f = _decode_base64_signature(service_person_signature, "tech_sig")
        if f:
            report.service_person_signature = f

    if client_signature:
        f = _decode_base64_signature(client_signature, "client_sig")
        if f:
            report.client_signature = f
            report.client_signed_at = timezone.now()
            report.status = ReportStatus.COMPLETED

    if (
        kwargs.get("client_approval_status") == "APPROVED" and
        report.client_approval_status != "APPROVED"
    ):
        report.approved_at = timezone.now()

    report.save()
    _sync_visit_from_report(report)

    if "kept_attachment_ids" in kwargs:
        kept_ids = kwargs.get("kept_attachment_ids", [])
        if not isinstance(kept_ids, list):
            kept_ids = [kept_ids]
        # Delete attachments not in the kept list
        ReportAttachment.objects.filter(service_report=report).exclude(id__in=kept_ids).delete()

    if files:
        for file in files:
            ReportAttachment.objects.create(
                service_report=report,
                file=file,
                file_name=file.name,
                file_size=file.size,
                file_type=file.content_type
            )

    return report


@tenant_atomic
def delete_service_report(*, report_id: uuid.UUID) -> None:
    """
    Delete a report. Its visit goes back to SCHEDULED -- the work it recorded
    is no longer on file -- unless the visit was cancelled meanwhile.
    """
    report = ServiceReport.objects.filter(id=report_id).first()
    if report is None:
        return
    visit_id = report.schedule_id
    report.delete()
    if visit_id:
        ServiceSchedule.objects.filter(id=visit_id).exclude(status=ScheduleStatus.CANCELLED).update(
            status=ScheduleStatus.SCHEDULED, started_at=None, completed_at=None
        )


@tenant_atomic
def record_client_signature(
    *, report: ServiceReport, signature_file: ContentFile, client_name: str
) -> ServiceReport:
    """
    The client signs through the public link. Completes the report and, through
    `_sync_visit_from_report`, the visit. The link token is rotated so the same
    link cannot sign twice.
    """
    report.client_signature = signature_file
    report.client_name = client_name
    report.client_signed_at = timezone.now()
    report.status = ReportStatus.COMPLETED
    report.sign_link_token = uuid.uuid4()
    report.save(
        update_fields=[
            "client_signature",
            "client_name",
            "client_signed_at",
            "status",
            "sign_link_token",
            "updated_at",
        ]
    )
    _sync_visit_from_report(report)
    return report


@tenant_atomic
def create_water_report(
    *,
    site_id: uuid.UUID,
    attachment=None,
    files: list | None = None,
    **kwargs
) -> WaterReport:
    site = ConfirmedSite.objects.filter(id=site_id).first()
    if not site:
        raise not_found("Site")

    valid_fields = {f.name for f in WaterReport._meta.get_fields()}
    filtered_kwargs = {}
    for k, v in kwargs.items():
        if k in valid_fields:
            if v == "" and k in ["ph", "tds", "hardness", "iron", "technician_user_id"]:
                filtered_kwargs[k] = None
            else:
                filtered_kwargs[k] = v

    report = WaterReport(
        site=site,
        **filtered_kwargs
    )
    if attachment:
        report.attachment = attachment
    report.save()

    if files:
        for file in files:
            ReportAttachment.objects.create(
                water_report=report,
                file=file,
                file_name=file.name,
                file_size=file.size,
                file_type=file.content_type
            )

    return report


@tenant_atomic
def update_water_report(
    *,
    report_id: uuid.UUID,
    attachment=None,
    files: list | None = None,
    **kwargs
) -> WaterReport:
    report = WaterReport.objects.filter(id=report_id).first()
    if not report:
        raise not_found("Water Report")

    for key, value in kwargs.items():
        if hasattr(report, key):
            if value == "" and key in ["technician_user_id"]:
                setattr(report, key, None)
            else:
                setattr(report, key, value)

    if attachment:
        report.attachment = attachment
    elif kwargs.get("clear_attachment") == "true":
        report.attachment = ""
    report.save()

    if "kept_attachment_ids" in kwargs:
        kept_ids = kwargs.get("kept_attachment_ids", [])
        if not isinstance(kept_ids, list):
            kept_ids = [kept_ids]
        ReportAttachment.objects.filter(water_report=report).exclude(id__in=kept_ids).delete()

    if files:
        for file in files:
            ReportAttachment.objects.create(
                water_report=report,
                file=file,
                file_name=file.name,
                file_size=file.size,
                file_type=file.content_type
            )

    return report


@tenant_atomic
def delete_water_report(*, report_id: uuid.UUID) -> None:
    WaterReport.objects.filter(id=report_id).delete()


# ---- Complaints ------------------------------------------------------------
#
# The visit rules (C-local-5): the complaint belongs to its SITE's unit, the
# assigned person is a real member of that unit, and status moves through
# `set_complaint_status` only. Who may do what:
#
#   manager (assigns, sees all)  -- passed in as `can_manage` by the view
#   the assigned person          -- works it: In progress, Resolved
#   whoever raised it            -- edits what they wrote, may reopen it

_COMPLAINT_TEXT_FIELDS = ("description", "priority")


def _attach_files(complaint: Complaint, files) -> None:
    for file in files or []:
        ReportAttachment.objects.create(
            territory_id=complaint.territory_id,
            complaint=complaint,
            file=file,
            file_name=file.name,
            file_size=file.size,
            file_type=file.content_type,
        )


def _assign_complaint(complaint, *, organization, site, user_id, actor_user_id) -> None:
    if not user_id:
        complaint.assigned_service_person_user_id = None
        complaint.assigned_service_person_name = ""
        complaint.assigned_by_user_id = None
        complaint.assigned_at = None
        return
    if str(complaint.assigned_service_person_user_id) == str(user_id):
        return
    name = _assignable_or_raise(organization=organization, site=site, user_id=user_id)
    complaint.assigned_service_person_user_id = user_id
    complaint.assigned_service_person_name = name
    complaint.assigned_by_user_id = actor_user_id
    complaint.assigned_at = timezone.now()


@tenant_atomic
def create_complaint(
    *,
    organization,
    site_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    can_manage: bool,
    assigned_user_id: uuid.UUID | None = None,
    attachment=None,
    files: list | None = None,
    **kwargs,
) -> Complaint:
    site = ConfirmedSite.objects.filter(id=site_id).first()
    if not site:
        raise not_found("Site")

    complaint = Complaint(
        territory_id=site.territory_id,  # the site's unit, not the person filing it
        site=site,
        complainant_user_id=actor_user_id,
        status=ComplaintStatus.OPEN,
        created_by_user_id=actor_user_id,
        **{k: kwargs[k] for k in _COMPLAINT_TEXT_FIELDS if k in kwargs},
    )
    if assigned_user_id:
        if not can_manage:
            raise AuthorizationError(
                "Only somebody who assigns complaints can choose who handles it."
            )
        _assign_complaint(
            complaint, organization=organization, site=site,
            user_id=assigned_user_id, actor_user_id=actor_user_id,
        )
    if attachment:
        complaint.attachment = attachment
    complaint.save()
    _attach_files(complaint, files)
    return complaint


@tenant_atomic
def update_complaint(
    *,
    organization,
    complaint_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    can_manage: bool,
    attachment=None,
    files: list | None = None,
    kept_attachment_ids: list | None = None,
    clear_attachment: bool = False,
    **kwargs,
) -> Complaint:
    """
    Edit what a complaint says, or who handles it. NOT ITS STATUS: that moves
    through `set_complaint_status`, which records who resolved it and how.
    """
    complaint = Complaint.objects.select_related("site").filter(id=complaint_id).first()
    if not complaint:
        raise not_found("Complaint")

    raised_it = str(complaint.complainant_user_id) == str(actor_user_id)
    if not (can_manage or raised_it):
        raise AuthorizationError("Only whoever raised this complaint, or a manager, can edit it.")

    for key in _COMPLAINT_TEXT_FIELDS:
        if key in kwargs:
            setattr(complaint, key, kwargs[key])
    if "assigned_user_id" in kwargs:
        if not can_manage:
            raise AuthorizationError(
                "Only somebody who assigns complaints can change who handles it."
            )
        _assign_complaint(
            complaint, organization=organization, site=complaint.site,
            user_id=kwargs["assigned_user_id"], actor_user_id=actor_user_id,
        )

    if attachment:
        complaint.attachment = attachment
    elif clear_attachment:
        complaint.attachment = ""
    complaint.updated_by_user_id = actor_user_id
    complaint.save()

    if kept_attachment_ids is not None:
        ReportAttachment.objects.filter(complaint=complaint).exclude(
            id__in=kept_attachment_ids
        ).delete()
    _attach_files(complaint, files)
    return complaint


#: Which status each one may move to, and who may move it there.
_COMPLAINT_MOVES = {
    ComplaintStatus.IN_PROGRESS: ({ComplaintStatus.OPEN}, "assignee"),
    ComplaintStatus.RESOLVED: ({ComplaintStatus.OPEN, ComplaintStatus.IN_PROGRESS}, "assignee"),
    ComplaintStatus.CLOSED: ({ComplaintStatus.RESOLVED}, "manager"),
    ComplaintStatus.OPEN: ({ComplaintStatus.RESOLVED, ComplaintStatus.CLOSED}, "raiser"),
}


@tenant_atomic
def set_complaint_status(
    *,
    complaint_id: uuid.UUID,
    status: str,
    actor_user_id: uuid.UUID,
    can_manage: bool,
    notes: str = "",
) -> Complaint:
    """
    Move a complaint along. Start work and Resolve belong to the assigned
    person; Close (after checking) to a manager; Reopen to whoever raised it.
    A manager may do any of them. Resolving needs a note of what was done.
    """
    complaint = Complaint.objects.filter(id=complaint_id).first()
    if not complaint:
        raise not_found("Complaint")
    if status not in _COMPLAINT_MOVES:
        raise InvalidInputError(
            "Unknown status.",
            field_errors=[FieldError(field="status", code="invalid", detail="Unknown status.")],
        )

    allowed_from, who = _COMPLAINT_MOVES[status]
    if complaint.status not in allowed_from:
        raise ConflictError(
            code="complaint_status",
            message=(
                f"A {complaint.get_status_display().lower()} complaint cannot be moved to "
                f"{ComplaintStatus(status).label.lower()}."
            ),
        )
    is_assignee = str(complaint.assigned_service_person_user_id) == str(actor_user_id)
    raised_it = str(complaint.complainant_user_id) == str(actor_user_id)
    permitted = can_manage or (who == "assignee" and is_assignee) or (who == "raiser" and raised_it)
    if not permitted:
        raise AuthorizationError(
            {
                "assignee": "Only the person this complaint is assigned to can do that.",
                "manager": "Only a manager can close a complaint.",
                "raiser": "Only whoever raised this complaint, or a manager, can reopen it.",
            }[who]
        )

    if status == ComplaintStatus.RESOLVED:
        if not (notes or "").strip():
            raise InvalidInputError(
                "Say what was done to resolve it.",
                field_errors=[
                    FieldError(field="notes", code="required", detail="Say what was done.")
                ],
            )
        complaint.resolved_at = timezone.now()
        complaint.resolved_by_user_id = actor_user_id
        complaint.resolution_notes = notes.strip()
    elif status == ComplaintStatus.OPEN:
        complaint.resolved_at = None
        complaint.resolved_by_user_id = None

    complaint.status = status
    complaint.updated_by_user_id = actor_user_id
    complaint.save()
    return complaint


@tenant_atomic
def delete_complaint(*, complaint_id: uuid.UUID) -> None:
    Complaint.objects.filter(id=complaint_id).delete()
