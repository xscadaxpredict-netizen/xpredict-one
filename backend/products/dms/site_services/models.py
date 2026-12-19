"""
Site Services models: Asset, ServiceRequest, WorkOrder, ServiceAppointment, AmcPlan,
ServiceSchedule, ServiceReport, ReportAttachment, WaterReport, Complaint.

`Asset` is the new base for Services (the owner, 2026-12-01, after Zoho FSM):
one installed machine. The older models still hang off `ConfirmedSite`; each is
deleted or reshaped when its replacement is built.

All models inherit ``TerritoryScopedModel`` (schema review #01 — every table
carries its own ``territory_id``).  Technician references use a plain UUID
plus a display-name snapshot (schema review #09).  Signatures are stored
as file paths, not Base64 (schema review #10).
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from django.db import models

from products.dms.homes import DEALERSHIP_RECORD
from shared.base_models import BaseModel, OwnedRecord, PeopleScopedManager, TerritoryScopedModel
from shared.exceptions import ConflictError

# ============================================================================
# Asset -- one installed machine (Services, 2026-12-01)
# ============================================================================

#: The parts of an asset's address -- the same block as a customer's
#: (`dms_sales.ADDRESS_PARTS`), repeated here because this module may not
#: import Sales' models for a constant.
ASSET_ADDRESS_PARTS = ("street1", "street2", "city", "state", "zip_code", "country")


class AssetStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    INACTIVE = "INACTIVE", "Inactive"


class Asset(TerritoryScopedModel, OwnedRecord):
    """
    AN ASSET IS ONE INSTALLED MACHINE (the owner, 2026-12-01). Its `item` says
    WHICH PRODUCT it is -- the car's model, while the asset is the car with its
    own number plate (`serial_number`), owner and address.

    The owner's choices for step 1:
    - the item is REQUIRED and must be a GOODS item;
    - the serial number is OPTIONAL, unique in the organisation when given
      (NULL when not, which the unique index lets repeat);
    - it belongs to a CUSTOMER (2026-12-01, Zoho Inventory's kind), and may
      name one of its contact persons;
    - its own address, filled from the customer's shipping address when none
      is given;
    - installed on, warranty expiry, Active / Inactive, notes.

    Filed and seen like a customer: at the creator's place, its creator's
    record, seen by them and those above them on DMS's chart.
    """

    home_kinds = DEALERSHIP_RECORD

    name = models.CharField(max_length=255)
    item = models.ForeignKey(
        "dms_sales.ProductCatalog",
        on_delete=models.PROTECT,
        related_name="assets",
    )
    serial_number = models.CharField(max_length=100, null=True, blank=True, unique=True)

    # PROTECT: an asset never loses its customer quietly. Deleting a contact
    # an asset names is refused by `delete_contact()` with a named error first.
    customer = models.ForeignKey(
        "dms_sales.Customer",
        on_delete=models.PROTECT,
        related_name="assets",
    )
    contact = models.ForeignKey(
        "dms_sales.Contact",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="assets",
    )

    street1 = models.CharField(max_length=255, blank=True, default="")
    street2 = models.CharField(max_length=255, blank=True, default="")
    city = models.CharField(max_length=100, blank=True, default="")
    state = models.CharField(max_length=100, blank=True, default="")
    zip_code = models.CharField(max_length=20, blank=True, default="")
    country = models.CharField(max_length=100, blank=True, default="")

    installed_on = models.DateField(null=True, blank=True)
    warranty_expires_on = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=10, choices=AssetStatus.choices, default=AssetStatus.ACTIVE
    )
    notes = models.TextField(blank=True, default="")

    people_fields = ("created_by_user_id", "owner_user_id")
    objects = PeopleScopedManager()
    # After `objects`, so `objects` stays the default manager (see `Customer`).
    all_territories = models.Manager()

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "-created_at"]),
            models.Index(fields=["territory_id", "item"], name="asset_unit_item"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(warranty_expires_on__isnull=True)
                | models.Q(installed_on__isnull=True)
                | models.Q(warranty_expires_on__gte=models.F("installed_on")),
                name="asset_warranty_after_installation",
            ),
        ]

    @property
    def party_name(self) -> str:
        """Who it belongs to, as lists show it: the customer's display name."""
        return self.customer.name

    def __str__(self) -> str:
        return f"{self.name} ({self.serial_number})" if self.serial_number else self.name


# ============================================================================
# Request -- a customer's ask for service (Services, 2026-12-01)
# ============================================================================


class RequestType(models.TextChoices):
    BREAKDOWN = "BREAKDOWN", "Breakdown"
    INSTALLATION = "INSTALLATION", "Installation"
    GENERAL_SERVICE = "GENERAL_SERVICE", "General service"
    OTHER = "OTHER", "Other"


class RequestPriority(models.TextChoices):
    LOW = "LOW", "Low"
    MEDIUM = "MEDIUM", "Medium"
    HIGH = "HIGH", "High"
    CRITICAL = "CRITICAL", "Critical"


class PreferredTime(models.TextChoices):
    ANY = "ANY", "Any time"
    MORNING = "MORNING", "Morning"
    AFTERNOON = "AFTERNOON", "Afternoon"
    EVENING = "EVENING", "Evening"


class RaisedVia(models.TextChoices):
    """
    How the customer asked (the owner, 2026-12-01: staff raise requests now, a
    customer portal later -- PORTAL joins this list with it).
    """

    PHONE = "PHONE", "Phone"
    WHATSAPP = "WHATSAPP", "WhatsApp"
    EMAIL = "EMAIL", "Email"
    SITE_VISIT = "SITE_VISIT", "Site visit"
    OTHER = "OTHER", "Other"


class RequestStatus(models.TextChoices):
    """
    New -> In Progress -> Completed, or Cancelled with a reason (the owner,
    2026-12-01). Moved by hand until work orders exist; then converting a
    request and completing its work order will move it. Only services move it.
    """

    NEW = "NEW", "New"
    IN_PROGRESS = "IN_PROGRESS", "In Progress"
    COMPLETED = "COMPLETED", "Completed"
    CANCELLED = "CANCELLED", "Cancelled"


class ServiceRequest(TerritoryScopedModel, OwnedRecord):
    """
    A REQUEST (Zoho FSM's first step; the owner, 2026-12-01): the customer
    asked for service. Replaces Site Services' complaints once it is in use.

    Raised by STAFF on the customer's behalf for now (phone, WhatsApp, ...): a
    customer portal comes later and will fill the customer and contact from who
    is signed in. Picking an asset fills the customer and the address.

    - `request_no` REQ/<code>/<FY>/<NNNN>, given at creation, never changed;
    - a summary (required), a description, a type, a priority;
    - a customer (required) and maybe one of its contact persons, and zero or more of THAT
      customer's assets (`RequestAsset`) -- an installation may have none yet;
    - where to go (the first asset's address, else the customer's shipping one);
    - when: due date, preferred date and time;
    - NO TECHNICIAN: in Zoho the person goes on the visit, not the request.

    Filed and seen like an asset: the creator's record, inside the territory wall.
    """

    home_kinds = DEALERSHIP_RECORD

    request_no = models.CharField(max_length=50, unique=True)
    summary = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    request_type = models.CharField(
        max_length=20, choices=RequestType.choices, default=RequestType.BREAKDOWN
    )
    priority = models.CharField(
        max_length=10, choices=RequestPriority.choices, default=RequestPriority.MEDIUM
    )
    raised_via = models.CharField(
        max_length=12, choices=RaisedVia.choices, default=RaisedVia.PHONE
    )

    customer = models.ForeignKey(
        "dms_sales.Customer",
        on_delete=models.PROTECT,
        related_name="service_requests",
    )
    contact = models.ForeignKey(
        "dms_sales.Contact",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="service_requests",
    )

    street1 = models.CharField(max_length=255, blank=True, default="")
    street2 = models.CharField(max_length=255, blank=True, default="")
    city = models.CharField(max_length=100, blank=True, default="")
    state = models.CharField(max_length=100, blank=True, default="")
    zip_code = models.CharField(max_length=20, blank=True, default="")
    country = models.CharField(max_length=100, blank=True, default="")

    due_date = models.DateField(null=True, blank=True)
    preferred_date = models.DateField(null=True, blank=True)
    preferred_time = models.CharField(
        max_length=10, choices=PreferredTime.choices, default=PreferredTime.ANY
    )

    status = models.CharField(
        max_length=12, choices=RequestStatus.choices, default=RequestStatus.NEW
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.TextField(blank=True, default="")
    # WHAT HAPPENED TO IT, oldest first: each status move (when, by whom, from,
    # to, why). Written only by services, like a visit's `history`.
    history = models.JSONField(default=list, blank=True)

    people_fields = ("created_by_user_id", "owner_user_id")
    objects = PeopleScopedManager()
    # After `objects`, so `objects` stays the default manager (see `Customer`).
    all_territories = models.Manager()

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "-created_at"]),
        ]

    @property
    def party_name(self) -> str:
        """Who asked, as lists show it: the customer's display name."""
        return self.customer.name

    def __str__(self) -> str:
        return f"{self.request_no} {self.summary}"


class RequestAsset(TerritoryScopedModel):
    """
    One asset a request is about. PROTECT on the asset: deleting an asset a
    request names is refused by `delete_asset()` with a named error first.
    """

    home_follows = ("request",)

    request = models.ForeignKey(
        ServiceRequest, on_delete=models.CASCADE, related_name="request_assets"
    )
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="request_links")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["request", "asset"], name="uq_request_asset"),
        ]
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.request_id} -> {self.asset_id}"


# ============================================================================
# Work Order -- the job itself (Services, 2026-12-02)
# ============================================================================


class WorkOrderStatus(models.TextChoices):
    """
    New -> In Progress -> Completed, or Cancelled with a reason (the owner,
    2026-12-02). Its APPOINTMENTS move it (2026-12-03) -- NEVER started by hand:
    the first one starting makes it In Progress, the last one
    completing (every service done) makes it Completed, a completed one taken
    back reopens it. Only services move it.
    """

    NEW = "NEW", "New"
    IN_PROGRESS = "IN_PROGRESS", "In Progress"
    COMPLETED = "COMPLETED", "Completed"
    CANCELLED = "CANCELLED", "Cancelled"


class WorkOrder(TerritoryScopedModel, OwnedRecord):
    """
    A WORK ORDER (Zoho FSM's job; the owner, 2026-12-02): WHAT is to be done,
    for which customer, on which of their machines, and where. WHEN and WHO go
    on its service appointments (the next step), never on the work order.

    Made three ways:
    - from a REQUEST ("Convert to work order"): it copies the request and the
      two stay linked; ONE LIVE work order per request (a cancelled one does not
      count), and the request follows it (In Progress, Completed, back to New);
    - DIRECTLY, for a customer picked on it (no request);
    - later from an AMC plan, automatically.

    - `wo_no` WO/<code>/<FY>/<NNNN>, given at creation, never changed;
    - a summary (required), a description, a type, a priority (a request's lists);
    - a customer (required), maybe one of its contact persons, and zero or more
      of THAT customer's active assets (`WorkOrderAsset`);
    - where to go; when it is due, and the preferred date and time;
    - SERVICES AND PARTS (`WorkOrderItem`, optional): the quote's line table,
      so chargeable work can be invoiced.

    Filed and seen like a request: the creator's record, inside the territory
    wall; one made from a request lives where the request lives.
    """

    home_kinds = DEALERSHIP_RECORD

    wo_no = models.CharField(max_length=50, unique=True)
    # The request it was made from, if any. PROTECT: a request with a work
    # order is not deleted (`delete_request()` refuses first, by name).
    request = models.ForeignKey(
        ServiceRequest,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="work_orders",
    )
    summary = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    work_type = models.CharField(
        max_length=20, choices=RequestType.choices, default=RequestType.BREAKDOWN
    )
    priority = models.CharField(
        max_length=10, choices=RequestPriority.choices, default=RequestPriority.MEDIUM
    )

    customer = models.ForeignKey(
        "dms_sales.Customer",
        on_delete=models.PROTECT,
        related_name="work_orders",
    )
    contact = models.ForeignKey(
        "dms_sales.Contact",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="work_orders",
    )

    street1 = models.CharField(max_length=255, blank=True, default="")
    street2 = models.CharField(max_length=255, blank=True, default="")
    city = models.CharField(max_length=100, blank=True, default="")
    state = models.CharField(max_length=100, blank=True, default="")
    zip_code = models.CharField(max_length=20, blank=True, default="")
    country = models.CharField(max_length=100, blank=True, default="")

    due_date = models.DateField(null=True, blank=True)
    preferred_date = models.DateField(null=True, blank=True)
    preferred_time = models.CharField(
        max_length=10, choices=PreferredTime.choices, default=PreferredTime.ANY
    )

    status = models.CharField(
        max_length=12, choices=WorkOrderStatus.choices, default=WorkOrderStatus.NEW
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.TextField(blank=True, default="")
    # WHAT HAPPENED TO IT, oldest first, as on a request. Written only by services.
    history = models.JSONField(default=list, blank=True)

    # MADE BY A SCHEDULE (Scheduled Maintenance, 2026-12-07): which schedule,
    # for which of its due dates. Both empty on a work order made by hand.
    # There is NO separate "visit" record (the owner, 2026-12-07): a schedule's
    # dates are worked out, and the work order made for one IS that visit --
    # its status says whether it is open, done or skipped (cancelled). One work
    # order per schedule per date, a cancelled one included, so a skipped date
    # is never offered again. PROTECT: `delete_maintenance_schedule()` refuses
    # first, by name.
    schedule = models.ForeignKey(
        "MaintenanceSchedule",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="work_orders",
    )
    scheduled_for = models.DateField(null=True, blank=True)

    people_fields = ("created_by_user_id", "owner_user_id")
    objects = PeopleScopedManager()
    # After `objects`, so `objects` stays the default manager (see `Customer`).
    all_territories = models.Manager()

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["schedule", "scheduled_for"], name="uq_work_order_schedule_date"
            ),
            models.CheckConstraint(
                condition=models.Q(schedule__isnull=True, scheduled_for__isnull=True)
                | models.Q(schedule__isnull=False, scheduled_for__isnull=False),
                name="work_order_schedule_has_a_date",
            ),
        ]

    @property
    def party_name(self) -> str:
        return self.customer.name

    def __str__(self) -> str:
        return f"{self.wo_no} {self.summary}"


class WorkOrderAsset(TerritoryScopedModel):
    """One asset a work order is for. PROTECT: `delete_asset()` refuses first, by name."""

    home_follows = ("work_order",)

    work_order = models.ForeignKey(
        WorkOrder, on_delete=models.CASCADE, related_name="work_order_assets"
    )
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="work_order_links")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["work_order", "asset"], name="uq_work_order_asset"),
        ]
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.work_order_id} -> {self.asset_id}"


class WorkOrderLineType(models.TextChoices):
    """
    Whether a work order line is work done or a thing supplied (the owner,
    2026-12-03): service appointments take SERVICE lines only.
    """

    SERVICE = "SERVICE", "Service"
    PART = "PART", "Part"


class WorkOrderItem(TerritoryScopedModel):
    """
    A SERVICE OR PART on a work order (2026-12-02): the quote's line, so
    chargeable work can be invoiced. The item's name is the server's (from the
    item); the description is optional beside an item; a catalogue item's base
    price is the catalogue's.

    `line_type` (the owner, 2026-12-03) is WRITTEN ON THE LINE when it is
    saved, as the price is: a Service item makes a Service line, a Goods item a
    Part; a typed line with no item says which it is (Service unless told).
    The item changing or going later never changes it.
    """

    home_follows = ("work_order",)

    work_order = models.ForeignKey(WorkOrder, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        "dms_sales.ProductCatalog",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="work_order_items",
    )
    item_name = models.CharField(max_length=255, blank=True, default="")
    description = models.CharField(max_length=500, blank=True, default="")
    hsn_code = models.CharField(max_length=20, blank=True, default="")
    unit = models.CharField(max_length=20, blank=True, default="")
    locked_base_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    locked_margin = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    locked_gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=18)
    quantity = models.PositiveIntegerField(default=1)
    line_type = models.CharField(
        max_length=10, choices=WorkOrderLineType.choices, default=WorkOrderLineType.SERVICE
    )

    class Meta:
        ordering = ["created_at"]

    @property
    def taxable_amount(self) -> Decimal:
        return (
            self.quantity * self.locked_base_price * (1 + self.locked_margin / Decimal(100))
        ).quantize(Decimal("0.01"))

    @property
    def total_amount(self) -> Decimal:
        return (self.taxable_amount * (1 + self.locked_gst_rate / Decimal(100))).quantize(
            Decimal("0.01")
        )

    def __str__(self) -> str:
        return self.item_name or self.description


# ============================================================================
# Service appointments (Zoho FSM's; the owner, 2026-12-03)
# ============================================================================


class AppointmentStatus(models.TextChoices):
    """
    Scheduled -> In Progress -> Completed, or Cancelled with a reason (the
    owner, 2026-12-03; no "Dispatched" until there are notifications).
    """

    SCHEDULED = "SCHEDULED", "Scheduled"
    IN_PROGRESS = "IN_PROGRESS", "In Progress"
    COMPLETED = "COMPLETED", "Completed"
    CANCELLED = "CANCELLED", "Cancelled"


class ServiceAppointment(TerritoryScopedModel, OwnedRecord):
    """
    A SERVICE APPOINTMENT (Zoho FSM's; the owner, 2026-12-03): ONE VISIT by
    one technician, on a date between two times, to do SOME OR ALL OF ONE WORK
    ORDER'S SERVICE LINES. A work order may have several; each service line is
    in one appointment at a time (`ServiceAppointmentLine`). Parts are never
    on an appointment -- the service report will say which were used.

    - `sa_no` SA/<code>/<FY>/<NNNN>, given at creation, never changed;
    - the work order (PROTECT: `delete_work_order()` refuses first, by name) --
      its customer, assets and address are the appointment's, read from it;
    - the TECHNICIAN: one person placed at the work order's territory or
      anywhere under it, with DMS -- OR NOBODY YET (the owner, 2026-12-07, as
      Zoho FSM): an UNASSIGNED appointment is filled in later and cannot be
      started until it is;
    - the date, start and end time; notes for the technician;
    - status, with history, as a work order's.

    UNASSIGNED, IT IS FILED AT ITS WORK ORDER'S TERRITORY (2026-12-07).
    FILED AT THE TECHNICIAN'S PLACE (the owner, 2026-12-03): the place they
    hold at the work order's territory or under it (`dms_place_within()`), so
    a branch technician sees a visit for their dealer's work order, and
    everybody above them -- the dealer included -- sees it too; another dealer
    does not. A new technician moves it. Seen by its creator AND its
    technician (and the people above them), inside the territory wall.
    """

    home_kinds = DEALERSHIP_RECORD

    sa_no = models.CharField(max_length=50, unique=True)
    work_order = models.ForeignKey(
        WorkOrder, on_delete=models.PROTECT, related_name="appointments"
    )
    scheduled_date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    # None: UNASSIGNED (2026-12-07) -- somebody is assigned later.
    technician_user_id = models.UUIDField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")

    status = models.CharField(
        max_length=12, choices=AppointmentStatus.choices, default=AppointmentStatus.SCHEDULED
    )
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.TextField(blank=True, default="")
    # WHAT HAPPENED TO IT, oldest first, as on a work order. Written only by services.
    history = models.JSONField(default=list, blank=True)

    people_fields = ("created_by_user_id", "technician_user_id", "owner_user_id")
    objects = PeopleScopedManager()
    # After `objects`, so `objects` stays the default manager (see `Customer`).
    all_territories = models.Manager()

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "scheduled_date"]),
            # "My appointments": one technician's visits in date order.
            models.Index(
                fields=["territory_id", "technician_user_id", "scheduled_date"],
                name="appt_technician_date",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="appt_ends_after_it_starts",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.sa_no} on {self.scheduled_date}"


class ServiceAppointmentLine(TerritoryScopedModel):
    """
    One of the work order's SERVICE lines that an appointment does. PROTECT on
    the line: a work order edit never drops a booked service silently
    (`_write_work_order_items()` refuses first, by name).
    """

    home_follows = ("appointment",)

    appointment = models.ForeignKey(
        ServiceAppointment, on_delete=models.CASCADE, related_name="lines"
    )
    work_order_item = models.ForeignKey(
        WorkOrderItem, on_delete=models.PROTECT, related_name="appointment_lines"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["appointment", "work_order_item"], name="uq_appointment_line"
            ),
        ]
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.appointment_id} -> {self.work_order_item_id}"


# ============================================================================
# Service reports, after Zoho FSM (the owner, 2026-12-08) -- one per appointment
# ============================================================================


class ReportState(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    SIGNED = "SIGNED", "Signed"


class SignedVia(models.TextChoices):
    """Where the customer signed: on the technician's device, or through a sign link."""

    DEVICE = "DEVICE", "On the device"
    LINK = "LINK", "By sign link"


#: A report file's stored path: `<tenant>/service-reports/<report id>/<32 hex>.<ext>`
#: -- up to about 155 characters with the longest tenant name (64). Django's
#: default of 100 is too short: an organisation with a long name could not
#: store a signature (found in the browser, 2026-12-08; the test tenant's name
#: is short, so no test saw it).
REPORT_FILE_PATH_MAX = 255


def _report_file_path(instance, filename: str) -> str:
    """`<tenant>/service-reports/<report id>/<random><ext>` in the PRIVATE store."""
    from config.private_files import tenant_file_path

    report_id = getattr(instance, "report_id", None) or instance.id
    return tenant_file_path("service-reports", str(report_id), filename=filename)


def _private_storage():
    from config.private_files import private_storage

    return private_storage()


class AppointmentReport(TerritoryScopedModel, OwnedRecord):
    """
    A SERVICE REPORT (Zoho FSM's; the owner, 2026-12-08): the signed record of
    ONE visit -- what was found, what was done, what was used -- signed by the
    technician and the customer. Screens say "Service Report"; the model has its
    own name because the old Site Services `ServiceReport` (on the old site and
    visit) keeps that one.

    - `sr_no` SR/<code>/<FY>/<NNNN>; ONE PER SERVICE APPOINTMENT, made from an
      appointment IN PROGRESS, filed where the appointment lives; the customer,
      asset, address, work order and technician are READ THROUGH the
      appointment, never copied;
    - findings and remarks; LINES (`AppointmentReportItem`): they start as the
      appointment's services and the work order's parts and the technician
      adds or deletes them. A SEPARATE RECORD (the owner's choice): the work
      order's own lines are never changed by the report;
    - photos (`AppointmentReportPhoto`); no readings for now (the owner);
    - SIGNATURES, in the PRIVATE store (Q48 -- never a public address): the
      technician's first, then the customer's name and signature, on the
      DEVICE or through a SIGN LINK (`sign_token`, seven days, single use).
      Changing the report clears the technician's signature and kills the link
      -- a signature vouches for what it saw;
    - DRAFT -> SIGNED: the customer's signature LOCKS it and COMPLETES ITS
      APPOINTMENT (the owner: a visit must have a signed report); REOPEN, with a
      reason, takes both back. A history.
    """

    home_follows = ("appointment",)

    sr_no = models.CharField(max_length=50, unique=True)
    appointment = models.OneToOneField(
        "ServiceAppointment", on_delete=models.PROTECT, related_name="report"
    )
    findings = models.TextField(blank=True, default="")
    remarks = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=10, choices=ReportState.choices, default=ReportState.DRAFT
    )

    technician_signature = models.FileField(
        upload_to=_report_file_path,
        storage=_private_storage,
        max_length=REPORT_FILE_PATH_MAX,
        blank=True,
        default="",
    )
    technician_signed_at = models.DateTimeField(null=True, blank=True)
    technician_signed_by_user_id = models.UUIDField(null=True, blank=True)

    customer_name = models.CharField(max_length=255, blank=True, default="")
    customer_signature = models.FileField(
        upload_to=_report_file_path,
        storage=_private_storage,
        max_length=REPORT_FILE_PATH_MAX,
        blank=True,
        default="",
    )
    customer_signed_at = models.DateTimeField(null=True, blank=True)
    customer_signed_via = models.CharField(
        max_length=10, choices=SignedVia.choices, blank=True, default=""
    )

    # THE SIGN LINK: the token in it IS the credential, so it is single use,
    # expires, and a new one kills the old one.
    sign_token = models.UUIDField(null=True, blank=True, unique=True)
    sign_token_expires_at = models.DateTimeField(null=True, blank=True)

    history = models.JSONField(default=list, blank=True)

    # SEEN LIKE ITS VISIT (the owner, 2026-12-09): a report is the record of
    # one appointment, so its people ARE the appointment's -- who booked it and
    # its technician, and everybody above either. Another technician at the
    # same territory does not see it (or its photos and signatures).
    # ITS OWN OWNER AND CREATOR TOO (2026-12-09): a report has an owner of its
    # own, and is still seen by whoever sees its visit.
    people_fields = (
        "owner_user_id",
        "created_by_user_id",
        "appointment__created_by_user_id",
        "appointment__technician_user_id",
        "appointment__owner_user_id",
    )
    objects = PeopleScopedManager()
    # After `objects`, so `objects` stays the default manager (see `Customer`).
    all_territories = models.Manager()

    class Meta:
        indexes = [models.Index(fields=["territory_id", "status"])]
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.sr_no


class AppointmentReportItem(TerritoryScopedModel):
    """
    One line of a service report: an item (a Service or a Part, as the item
    says), how many, a note. No prices -- it records what was done. A line
    copied from an old work order line with no item keeps its name.
    """

    home_follows = ("report",)

    report = models.ForeignKey(
        AppointmentReport, on_delete=models.CASCADE, related_name="items"
    )
    product = models.ForeignKey(
        "dms_sales.ProductCatalog",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="appointment_report_items",
    )
    item_name = models.CharField(max_length=255)
    line_type = models.CharField(max_length=10, choices=WorkOrderLineType.choices)
    quantity = models.PositiveIntegerField(default=1)
    description = models.CharField(max_length=500, blank=True, default="")
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "created_at"]

    def __str__(self) -> str:
        return f"{self.report_id} {self.item_name} x{self.quantity}"


class AppointmentReportPhoto(TerritoryScopedModel):
    """A photo on a service report, in the PRIVATE store (Q48)."""

    home_follows = ("report",)

    report = models.ForeignKey(
        AppointmentReport, on_delete=models.CASCADE, related_name="photos"
    )
    file = models.FileField(
        upload_to=_report_file_path, storage=_private_storage, max_length=REPORT_FILE_PATH_MAX
    )
    caption = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.report_id} photo"


# ============================================================================
# AMC plans -- THE CONTRACT ONLY (the owner, 2026-12-04; split 2026-12-07)
# ============================================================================


def amc_types_fitting_q(territory_id, root_id) -> models.Q:
    """
    THE AMC TYPES THAT FIT ONE TERRITORY (R4, the owner 2026-12-19), the items'
    rule (`items_fitting_q()`): at the organisation (the root), its own; at a
    territory, its own and the organisation's SHARED ones; nowhere, the shared
    ones. A region's types no longer reach the dealers under it.
    """
    shared = models.Q(territory_id=root_id, shared=True)
    if territory_id is None:
        return shared
    if territory_id == root_id:
        return models.Q(territory_id=root_id)
    return models.Q(territory_id=territory_id) | shared


class AmcPlanType(TerritoryScopedModel):
    """
    AN AMC TYPE -- THE ORGANISATION'S OWN (the owner, 2026-12-07: "what if users
    want a new type with defined clauses and documents?"), managed in DMS
    settings -> Masters -> AMC Types.

    FILED AT A TERRITORY (2026-12-08), AND THE ORGANISATION MAY SHARE ITS OWN
    (R4, the owner 2026-12-19, as items and roles): a territory's type is used
    there only; the organisation's at the organisation, and everywhere when
    SHARED -- used there, never changed there. See `amc_types_fitting_q()`.
    The territory is fixed once made.

    - a name (unique at its territory, case ignored) and a short description;
    - COVERS PARTS: what "Comprehensive" really means -- whether a visit's
      parts are part of the contract (later billing reads it);
    - CLAUSES (`AmcPlanTypeClause`, in order): COPIED onto each plan when it is
      made, so a signed plan never changes when the type is edited later;
    - DOCUMENTS (`AmcPlanTypeDocument`): the terms PDF, a brochure, a rate
      card -- read from the type, not copied;
    - Active / Inactive: an inactive type is not offered on new plans; plans
      already on it keep it. A type in use is never deleted.

    Every organisation starts with Comprehensive (covers parts) and
    Non-Comprehensive (does not), shared -- the two fixed choices this replaces.
    """

    home_kinds = DEALERSHIP_RECORD

    name = models.CharField(max_length=100)
    description = models.CharField(max_length=255, blank=True, default="")
    covers_parts = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    # "Shared with territories" (R4): only on the organisation's own types.
    # Switched off, it is not offered on new plans there; plans on it keep it.
    shared = models.BooleanField(default=False)

    class Meta:
        ordering = ["name"]
        constraints = [
            # Unique PER TERRITORY: North and South may each have their own
            # "Gold" (case is ignored by the services, which say so by name).
            models.UniqueConstraint(
                fields=["territory_id", "name"], name="uq_amc_plan_type_territory_name"
            ),
        ]

    @classmethod
    def assert_may_move(cls, *, from_id, to_id) -> None:
        """
        DELETE TERRITORY moves its types with its records; names are unique at a
        territory, so a clash refuses first, naming the type (R4).
        """
        there = {
            name.lower()
            for name in cls.all_territories.filter(territory_id=to_id).values_list(
                "name", flat=True
            )
        }
        for name in cls.all_territories.filter(territory_id=from_id).values_list(
            "name", flat=True
        ):
            if name.lower() in there:
                raise ConflictError(
                    code="amc_type_name_clash_at_target",
                    message=f"The chosen territory already has an AMC type named {name}. "
                    "Rename one of them first, or choose another territory.",
                )

    def __str__(self) -> str:
        return self.name


class AmcPlanTypeClause(BaseModel):
    """
    One clause of an AMC type, in order (`position`). NOT territory-scoped on
    purpose: it is only ever reached through its type, which is the gate -- a
    territory filter here would hand a dealership a root type with its clauses
    missing.
    """

    plan_type = models.ForeignKey(
        AmcPlanType, on_delete=models.CASCADE, related_name="clauses"
    )
    text = models.TextField()
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "created_at"]

    def __str__(self) -> str:
        return f"{self.plan_type_id} #{self.position}"


class AmcPlanTypeDocument(BaseModel):
    """
    A document of an AMC type: a title and the file. Reached only through its
    type, like the clauses. NOTE (Q48, open): an uploaded file can be opened by
    anybody who has its address today.
    """

    plan_type = models.ForeignKey(
        AmcPlanType, on_delete=models.CASCADE, related_name="documents"
    )
    title = models.CharField(max_length=255)
    file = models.FileField(upload_to="site_services/amc_types/%Y/%m/")

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return self.title


class AmcFrequency(models.TextChoices):
    """
    HOW OFTEN A VISIT IS DUE (the owner, 2026-12-04): a fixed choice, not free
    text, so the visits can be worked out. `AMC_FREQUENCY_MONTHS` says how many
    months apart. Not on the AMC plan any more (the split, 2026-12-07): kept
    for SCHEDULED MAINTENANCE, which owns the interval and the visits.
    """

    MONTHLY = "MONTHLY", "Monthly"
    EVERY_2_MONTHS = "EVERY_2_MONTHS", "Every 2 months"
    QUARTERLY = "QUARTERLY", "Quarterly"
    EVERY_4_MONTHS = "EVERY_4_MONTHS", "Every 4 months"
    HALF_YEARLY = "HALF_YEARLY", "Half-yearly"
    YEARLY = "YEARLY", "Yearly"


AMC_FREQUENCY_MONTHS: dict[str, int] = {
    AmcFrequency.MONTHLY: 1,
    AmcFrequency.EVERY_2_MONTHS: 2,
    AmcFrequency.QUARTERLY: 3,
    AmcFrequency.EVERY_4_MONTHS: 4,
    AmcFrequency.HALF_YEARLY: 6,
    AmcFrequency.YEARLY: 12,
}


class AmcTenure(models.IntegerChoices):
    """
    HOW LONG THE CONTRACT RUNS (the owner, 2026-12-04), in months: 3, 6 or 9
    months, or 1 to 5 years. The person gives the start date; the END DATE IS
    WORKED OUT from it (`amc_end_date()`), never typed.
    """

    THREE_MONTHS = 3, "3 months"
    SIX_MONTHS = 6, "6 months"
    NINE_MONTHS = 9, "9 months"
    ONE_YEAR = 12, "1 year"
    TWO_YEARS = 24, "2 years"
    THREE_YEARS = 36, "3 years"
    FOUR_YEARS = 48, "4 years"
    FIVE_YEARS = 60, "5 years"


class AmcPlanStatus(models.TextChoices):
    """
    STORED: Active or Cancelled (with a reason). What lists show -- Upcoming /
    Active / Expired / Cancelled -- is worked out from the period on India's
    date (`amc_plan_state()`), never stored, as a quote's Expired is.
    """

    ACTIVE = "ACTIVE", "Active"
    CANCELLED = "CANCELLED", "Cancelled"


class AmcPlan(TerritoryScopedModel, OwnedRecord):
    """
    AN AMC PLAN = THE CONTRACT ONLY (the owner, 2026-12-04; SPLIT 2026-12-07):
    one maintenance contract with a customer, so an ASSET can say whether it is
    under AMC, of which kind and for what period. How often each asset is
    serviced, its visits and what they do belong to SCHEDULED MAINTENANCE.

    - `amc_no` AMC/<code>/<FY>/<NNNN>, given at creation, never changed;
    - the CUSTOMER (required, fixed once made) and ONE OR MORE OF ITS ACTIVE
      ASSETS (`AmcPlanAsset`; the owner: several assets per plan);
    - its AMC TYPE (`AmcPlanType`, the organisation's own; its clauses copied
      onto the plan, `AmcPlanClause`);
    - the PERIOD: a start date and a TENURE (`AmcTenure`, the owner,
      2026-12-04); the end date (both days included) is WORKED OUT from them;
    - notes; status Active / Cancelled with a reason, and a history.

    NO DOUBLE COVER: an asset is in at most one live (not cancelled) plan for
    any day -- a renewal is a new plan starting after the old one ends.

    Filed and seen like a work order: at the creator's place, the creator's
    record, inside the territory wall.
    """

    home_kinds = DEALERSHIP_RECORD

    amc_no = models.CharField(max_length=50, unique=True)
    customer = models.ForeignKey(
        "dms_sales.Customer",
        on_delete=models.PROTECT,
        related_name="amc_plans",
    )
    # THE ORGANISATION'S OWN TYPE (2026-12-07; was a fixed Comprehensive /
    # Non-Comprehensive). PROTECT: a type in use is not deleted --
    # `delete_amc_type()` refuses first, by name.
    plan_type = models.ForeignKey(AmcPlanType, on_delete=models.PROTECT, related_name="plans")
    start_date = models.DateField()
    tenure_months = models.PositiveSmallIntegerField(
        choices=AmcTenure.choices, default=AmcTenure.ONE_YEAR
    )
    # Worked out from the start and the tenure (`amc_end_date()`); stored so
    # lists, filters and the double-cover check can ask for it.
    end_date = models.DateField()
    notes = models.TextField(blank=True, default="")

    status = models.CharField(
        max_length=10, choices=AmcPlanStatus.choices, default=AmcPlanStatus.ACTIVE
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.TextField(blank=True, default="")
    # WHAT HAPPENED TO IT, oldest first, as on a work order. Written only by services.
    history = models.JSONField(default=list, blank=True)

    people_fields = ("created_by_user_id", "owner_user_id")
    objects = PeopleScopedManager()
    # After `objects`, so `objects` stays the default manager (see `Customer`).
    all_territories = models.Manager()

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "end_date"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="amc_plan_ends_after_it_starts",
            ),
            models.CheckConstraint(
                condition=models.Q(tenure_months__in=[3, 6, 9, 12, 24, 36, 48, 60]),
                name="amc_plan_tenure_is_a_choice",
            ),
        ]

    @property
    def party_name(self) -> str:
        return self.customer.name

    def __str__(self) -> str:
        return f"{self.amc_no} {self.customer_id}"


class AmcPlanClause(TerritoryScopedModel):
    """
    One clause of a plan, in order: COPIED from its type when the plan is made
    (or its type changes), then the plan's own -- editing the type later never
    changes a signed plan.
    """

    home_follows = ("plan",)

    plan = models.ForeignKey(AmcPlan, on_delete=models.CASCADE, related_name="clauses")
    text = models.TextField()
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "created_at"]

    def __str__(self) -> str:
        return f"{self.plan_id} #{self.position}"


class AmcPlanAsset(TerritoryScopedModel):
    """One asset a plan covers. PROTECT: `delete_asset()` refuses first, by name."""

    home_follows = ("plan",)

    plan = models.ForeignKey(AmcPlan, on_delete=models.CASCADE, related_name="plan_assets")
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="amc_plan_links")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["plan", "asset"], name="uq_amc_plan_asset"),
        ]
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.plan_id} -> {self.asset_id}"


# ============================================================================
# Scheduled Maintenance (the owner, 2026-12-07: the AMC split, step B)
# ============================================================================


class MaintenanceScheduleStatus(models.TextChoices):
    """Stored: Active or Cancelled (with a reason), as an AMC plan."""

    ACTIVE = "ACTIVE", "Active"
    CANCELLED = "CANCELLED", "Cancelled"


class MaintenanceSchedule(TerritoryScopedModel):
    """
    A SCHEDULED MAINTENANCE (Zoho FSM's; the owner, 2026-12-07): a STANDING
    INSTRUCTION -- "service this asset, under this AMC plan, this often, and
    each visit looks like this". It is not a visit; visits come out of it.

    - `sm_no` SM/<code>/<FY>/<NNNN>, given at creation, never changed;
    - the AMC PLAN (live when made) and ONE OF ITS ASSETS -- both fixed once
      made; the customer is the plan's, read through it. An asset may have two
      schedules under one plan (a quarterly service and a yearly overhaul);
    - HOW OFTEN (`frequency`, the fixed list) and the FIRST VISIT DATE (the
      plan's start unless told; inside the plan's period);
    - A WORK ORDER TEMPLATE: summary (required), type, priority, description
      and lines (`MaintenanceScheduleItem`, every line an item, as on a work
      order);
    - AN APPOINTMENT TEMPLATE: start and end time, notes. NO TECHNICIAN (the
      owner, 2026-12-07): nobody knows months ahead who will go; a visit's
      appointment is made unassigned;
    - status Active / Cancelled with a reason, and a history.

    ITS DATES ARE WORKED OUT, NEVER STORED (the owner, 2026-12-07:
    `maintenance_dates()`): the first visit date, then every N months counted
    from it, never past the plan's end. A date becomes real when a work order
    is made for it (`WorkOrder.schedule` + `scheduled_for`) -- that work order
    IS the visit. A cancelled schedule, or one whose plan is cancelled or
    expired, makes no more.

    LIVES WHERE ITS PLAN LIVES and is seen by whoever may see the plan (the
    owner, 2026-12-07).
    """

    home_follows = ("plan",)

    sm_no = models.CharField(max_length=50, unique=True)
    plan = models.ForeignKey(AmcPlan, on_delete=models.PROTECT, related_name="schedules")
    asset = models.ForeignKey(
        Asset, on_delete=models.PROTECT, related_name="maintenance_schedules"
    )
    frequency = models.CharField(max_length=20, choices=AmcFrequency.choices)
    first_visit_date = models.DateField()

    # The work order template.
    summary = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    work_type = models.CharField(
        max_length=20, choices=RequestType.choices, default=RequestType.GENERAL_SERVICE
    )
    priority = models.CharField(
        max_length=10, choices=RequestPriority.choices, default=RequestPriority.MEDIUM
    )

    # THE OWNER (the owner, 2026-12-08): every work order and
    # appointment the daily run makes for this schedule is made IN THEIR NAME
    # -- a work order is seen by its creator and everybody above them on the
    # chart, so a work order made by "nobody" would be seen by the owner alone.
    # The creator unless changed; somebody placed at the schedule's territory or
    # above it (or the owner). When they leave, Edit names another and every
    # LATER work order follows; ones already made keep theirs. A control-plane
    # user id, as `created_by_user_id`. Nullable only for the backfill.
    owner_user_id = models.UUIDField(null=True, blank=True)

    # The appointment template -- no technician.
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    appointment_notes = models.TextField(blank=True, default="")

    status = models.CharField(
        max_length=10,
        choices=MaintenanceScheduleStatus.choices,
        default=MaintenanceScheduleStatus.ACTIVE,
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.TextField(blank=True, default="")
    # WHAT HAPPENED TO IT, oldest first, as on a plan. Written only by services.
    history = models.JSONField(default=list, blank=True)
    # MISSED VISITS SKIPPED ON PURPOSE (the owner, 2026-12-08): a visit whose
    # date passed with nothing made is MISSED until somebody makes it late or
    # SKIPS it with a reason -- `{"date", "reason", "by", "at"}`, oldest first.
    # Undo skip takes an entry out again. Written only by services. Nothing is
    # made for a skipped date, so no work order number is used up.
    skipped_visits = models.JSONField(default=list, blank=True)

    # SEEN BY ITS OWN OWNER AND CREATOR, AND LIKE ITS PLAN (2026-12-09): a child
    # with an owner of its own is still seen by whoever sees its plan.
    people_fields = (
        "owner_user_id",
        "created_by_user_id",
        "plan__owner_user_id",
        "plan__created_by_user_id",
    )
    objects = PeopleScopedManager()
    # After `objects`, so `objects` stays the default manager (see `Customer`).
    all_territories = models.Manager()

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "status"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(start_time__isnull=True)
                | models.Q(end_time__isnull=True)
                | models.Q(end_time__gt=models.F("start_time")),
                name="maintenance_schedule_ends_after_it_starts",
            ),
        ]
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.sm_no} {self.summary}"


class MaintenanceScheduleItem(TerritoryScopedModel):
    """
    A LINE OF THE WORK ORDER TEMPLATE -- THE WORK ORDER'S OWN LINE (the owner,
    2026-12-07: "match them"): an item (service or part), a description, HSN,
    unit, margin, tax and a quantity, copied onto each work order the schedule
    makes. The BASE PRICE is not kept: it is the catalogue's, read when shown
    and locked when each work order is made, as a work order's always is.
    PROTECT on the item: items are deactivated, never deleted.
    """

    home_follows = ("schedule",)

    schedule = models.ForeignKey(
        MaintenanceSchedule, on_delete=models.CASCADE, related_name="items"
    )
    product = models.ForeignKey(
        "dms_sales.ProductCatalog",
        on_delete=models.PROTECT,
        related_name="maintenance_schedule_items",
    )
    quantity = models.PositiveIntegerField(default=1)
    description = models.CharField(max_length=500, blank=True, default="")
    hsn_code = models.CharField(max_length=20, blank=True, default="")
    unit = models.CharField(max_length=20, blank=True, default="")
    margin = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=18)

    class Meta:
        ordering = ["created_at"]

    @property
    def line_type(self) -> str:
        """Service or Part, as the item is -- a work order line's rule (`_line_type`)."""
        from products.dms.sales.models import ItemType

        return (
            WorkOrderLineType.SERVICE
            if self.product.item_type == ItemType.SERVICE
            else WorkOrderLineType.PART
        )

    @property
    def total_amount(self) -> Decimal:
        """What the line comes to TODAY: the catalogue's base price, the margin, the tax."""
        taxable = (
            self.quantity * self.product.base_price * (1 + self.margin / Decimal(100))
        ).quantize(Decimal("0.01"))
        return (taxable * (1 + self.gst_rate / Decimal(100))).quantize(Decimal("0.01"))

    def __str__(self) -> str:
        return f"{self.schedule_id}: {self.product_id} x{self.quantity}"


# ============================================================================
# SiteServiceProfile
# ============================================================================

class SiteServiceProfile(TerritoryScopedModel):
    """
    Service details for a confirmed site, editable from the Scheduling screen.
    """

    # Lives wherever its site lives.
    home_follows = ("site",)
    site = models.OneToOneField(
        "dms_sales.ConfirmedSite",
        on_delete=models.CASCADE,
        related_name="service_profile",
    )
    dc_number = models.CharField(max_length=100, blank=True, default="")
    service_type = models.CharField(max_length=100, blank=True, default="")
    service_interval_days = models.PositiveIntegerField(null=True, blank=True)
    last_serviced_date = models.DateField(null=True, blank=True)

    technician_user_id = models.UUIDField(null=True, blank=True)
    technician_display_name = models.CharField(max_length=255, blank=True, default="")
    notes = models.TextField(blank=True, default="")

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "site_id"]),
        ]

    def __str__(self) -> str:
        return f"Profile for {self.site_id}"


# ============================================================================
# ServiceSchedule
# ============================================================================

class ScheduleStatus(models.TextChoices):
    SCHEDULED = "SCHEDULED", "Scheduled"
    IN_PROGRESS = "IN_PROGRESS", "In Progress"
    COMPLETED = "COMPLETED", "Completed"
    MISSED = "MISSED", "Missed"
    CANCELLED = "CANCELLED", "Cancelled"


class ServiceSchedule(TerritoryScopedModel):
    """
    A scheduled service visit for a confirmed site.

    Frontend ref: ScheduleEntry interface — date, time, type, technician,
    status, notes.  ScheduleModal — siteId, serviceType, scheduledDate,
    technician, notes.
    """

    # Lives wherever its site lives.
    home_follows = ("site",)

    site = models.ForeignKey(
        "dms_sales.ConfirmedSite",
        on_delete=models.CASCADE,
        related_name="service_schedules",
    )
    # The AMC quote that spawned this schedule (if any).
    amc_quote = models.ForeignKey(
        "dms_sales.Quotation",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="service_schedules",
    )

    service_type = models.CharField(max_length=100, blank=True, default="")
    scheduled_date = models.DateField()
    scheduled_time = models.TimeField(null=True, blank=True)

    # THE TECHNICIAN IS A PERSON, not a typed name: an active member of the
    # site's own unit with DMS access (a dealer's people for a dealer's site,
    # the organisation's own people for a head-office site). The id points at
    # `accounts_user` in the control database, so it is a plain UUID checked
    # by `services._assignable_or_raise`, not a foreign key. The name is a
    # snapshot taken at assignment, so an old visit still reads correctly
    # after somebody is renamed or leaves.
    technician_user_id = models.UUIDField(null=True, blank=True)
    technician_display_name = models.CharField(max_length=255, blank=True, default="")
    assigned_by_user_id = models.UUIDField(null=True, blank=True)
    assigned_at = models.DateTimeField(null=True, blank=True)

    # THE VISIT'S LIFE, moved only by services -- never by a PATCH:
    #   SCHEDULED -> IN_PROGRESS (its report filed)
    #             -> COMPLETED   (the client signed that report)
    #   SCHEDULED / IN_PROGRESS -> CANCELLED (a manager, with a reason)
    # "Overdue" is not stored: it is a SCHEDULED visit whose date has passed.
    status = models.CharField(
        max_length=20,
        choices=ScheduleStatus.choices,
        default=ScheduleStatus.SCHEDULED,
    )
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.TextField(blank=True, default="")
    notes = models.TextField(blank=True, default="")

    # WHAT HAPPENED TO THIS VISIT, oldest first: cancelled (when, by whom, why)
    # and rescheduled (from which date to which). A cancelled visit is
    # rescheduled in place rather than replaced, so this is where the
    # cancellation stays on record. Written only by services.
    history = models.JSONField(default=list, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "scheduled_date"]),
            models.Index(fields=["territory_id", "site_id"]),
            # "My visits": one technician's visits in date order.
            models.Index(
                fields=["territory_id", "technician_user_id", "scheduled_date"],
                name="sched_unit_tech_date",
            ),
        ]

    def __str__(self) -> str:
        return f"Schedule: {self.site_id} on {self.scheduled_date}"


# ============================================================================
# ServiceReport
# ============================================================================

class ReportStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    IN_PROGRESS = "IN_PROGRESS", "In Progress"
    COMPLETED = "COMPLETED", "Completed"
    AWAITING_CLIENT_SIGN = "AWAITING_CLIENT_SIGN", "Awaiting Client Signature"


class ApprovalStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"


class ServiceReport(TerritoryScopedModel):
    """
    A service report filed by a technician after visiting a site.

    Frontend ref: ServiceReportModal — siteId, zone, technician, date,
    remarks, servicePersonName, servicePersonSignature, clientName,
    clientSignature, attachments.

    ServiceReportEntry — report_code, date, technician, zone, remarks, status.
    """

    # Lives wherever its site lives.
    home_follows = ("site",)

    site = models.ForeignKey(
        "dms_sales.ConfirmedSite",
        on_delete=models.PROTECT,
        related_name="service_reports",
    )
    # ONE REPORT PER VISIT. Its signature is what completes the visit, so a
    # second report for the same visit would make "which one completed it"
    # unanswerable. Nullable: a breakdown call with no visit booked still
    # gets a report. SET_NULL: deleting a visit keeps the signed report.
    schedule = models.OneToOneField(
        ServiceSchedule,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="service_report",
    )

    report_code = models.CharField(max_length=50, blank=True, default="")
    service_date = models.DateField()

    # Schema review #09: technician stored as UUID + display name.
    technician_user_id = models.UUIDField(null=True, blank=True)
    technician_display_name = models.CharField(max_length=255, blank=True, default="")

    remarks = models.TextField(blank=True, default="")

    # ---- Signatures (schema review #10: file paths, not Base64) ----
    service_person_name = models.CharField(max_length=255)
    service_person_signature = models.FileField(
        upload_to="reports/signatures/tech/",
        blank=True,
        default="",
    )

    client_name = models.CharField(max_length=255, blank=True, default="")
    client_signature = models.FileField(
        upload_to="reports/signatures/client/",
        blank=True,
        default="",
    )
    client_signed_at = models.DateTimeField(null=True, blank=True)

    status = models.CharField(
        max_length=30,
        choices=ReportStatus.choices,
        default=ReportStatus.PENDING,
    )

    # Review outcome: approve when everything is correct, reject otherwise.
    client_approval_status = models.CharField(
        max_length=30,
        choices=ApprovalStatus.choices,
        default=ApprovalStatus.PENDING,
    )
    approval_remarks = models.TextField(blank=True, default="")
    approved_at = models.DateTimeField(null=True, blank=True)
    sign_link_token = models.UUIDField(default=uuid.uuid4, db_index=True)

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "site_id"]),
            models.Index(fields=["territory_id", "-service_date"]),
        ]

    def __str__(self) -> str:
        return f"Report {self.report_code} — {self.site_id}"


# ============================================================================
# ReportAttachment
# ============================================================================

class ReportAttachment(TerritoryScopedModel):
    """
    A file (photo, PDF, etc.) attached to a service report.

    Frontend ref: ServiceReportModal — file input with multiple accept types.
    """

    # Lives wherever the report or complaint it is attached to lives.
    home_follows = ("service_report", "water_report", "complaint")

    service_report = models.ForeignKey(
        ServiceReport,
        on_delete=models.CASCADE,
        related_name="attachments",
        null=True,
        blank=True,
    )
    water_report = models.ForeignKey(
        "WaterReport",
        on_delete=models.CASCADE,
        related_name="attachments",
        null=True,
        blank=True,
    )
    complaint = models.ForeignKey(
        "Complaint",
        on_delete=models.CASCADE,
        related_name="attachments",
        null=True,
        blank=True,
    )
    file = models.FileField(upload_to="reports/attachments/")
    file_name = models.CharField(max_length=255, blank=True, default="")
    file_type = models.CharField(max_length=50, blank=True, default="")
    file_size = models.PositiveIntegerField(default=0)

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "service_report_id"]),
            models.Index(fields=["territory_id", "water_report_id"]),
            models.Index(fields=["territory_id", "complaint_id"]),
        ]

    def __str__(self) -> str:
        return self.file_name or str(self.file)


# ============================================================================
# WaterReport
# ============================================================================

class WaterReport(TerritoryScopedModel):
    """
    Water quality report for a deployed site.

    Frontend ref: WaterReportEntry — date, ph, tds, hardness, iron,
    technician, remarks.  WaterReportModal — siteId, date, attachment.
    """

    # Lives wherever its site lives.
    home_follows = ("site",)

    site = models.ForeignKey(
        "dms_sales.ConfirmedSite",
        on_delete=models.PROTECT,
        related_name="water_reports",
    )
    date_tested = models.DateField()

    # Water quality parameters shown in the WaterReportEntry table.
    ph = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    tds = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    hardness = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    iron = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)

    technician_user_id = models.UUIDField(null=True, blank=True)
    technician_display_name = models.CharField(max_length=255, blank=True, default="")

    remarks = models.TextField(blank=True, default="")
    attachment = models.FileField(
        upload_to="reports/water/",
        blank=True,
        default="",
    )

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "site_id"]),
            models.Index(fields=["territory_id", "-date_tested"]),
        ]

    def __str__(self) -> str:
        return f"Water Report: {self.site_id} on {self.date_tested}"


# ============================================================================
# Complaint
# ============================================================================

class ComplaintPriority(models.TextChoices):
    LOW = "LOW", "Low"
    MEDIUM = "MEDIUM", "Medium"
    HIGH = "HIGH", "High"
    CRITICAL = "CRITICAL", "Critical"


class ComplaintStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    IN_PROGRESS = "IN_PROGRESS", "In Progress"
    RESOLVED = "RESOLVED", "Resolved"
    CLOSED = "CLOSED", "Closed"


class Complaint(TerritoryScopedModel):
    """
    A customer complaint about a deployed site.

    Frontend ref: ComplaintEntry — date, issue, priority, status,
    servicePersonName, siteId.  ComplaintModal — issue, servicePersonName,
    attachment.
    """

    # Lives wherever its site lives.
    home_follows = ("site",)

    site = models.ForeignKey(
        "dms_sales.ConfirmedSite",
        on_delete=models.PROTECT,
        related_name="complaints",
    )
    # The platform user who logged the complaint (customer or dealer rep).
    complainant_user_id = models.UUIDField(null=True, blank=True)

    description = models.TextField()
    priority = models.CharField(
        max_length=10,
        choices=ComplaintPriority.choices,
        default=ComplaintPriority.MEDIUM,
    )
    status = models.CharField(
        max_length=15,
        choices=ComplaintStatus.choices,
        default=ComplaintStatus.OPEN,
    )

    # THE ASSIGNED PERSON, the same rule as a visit's technician (C-local-5):
    # an active member of the site's own unit with DMS access, checked by the
    # service; the name is a snapshot taken at assignment.
    assigned_service_person_name = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )
    assigned_service_person_user_id = models.UUIDField(null=True, blank=True)
    assigned_by_user_id = models.UUIDField(null=True, blank=True)
    assigned_at = models.DateTimeField(null=True, blank=True)

    attachment = models.FileField(
        upload_to="complaints/",
        blank=True,
        default="",
    )
    # STATUS MOVES THROUGH `set_complaint_status`, never a PATCH:
    #   OPEN -> IN_PROGRESS -> RESOLVED (with what was done) -> CLOSED
    #   RESOLVED / CLOSED -> OPEN (reopened)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by_user_id = models.UUIDField(null=True, blank=True)
    resolution_notes = models.TextField(blank=True, default="")

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "site_id"]),
            models.Index(fields=["territory_id", "-created_at"]),
            # "My complaints": the assigned person's own.
            models.Index(
                fields=["territory_id", "assigned_service_person_user_id"],
                name="complaint_unit_assignee",
            ),
        ]

    def __str__(self) -> str:
        return f"Complaint: {self.description[:50]}"
