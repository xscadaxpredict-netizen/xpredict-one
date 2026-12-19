"""
Serializers for Site Services.
"""

from rest_framework import serializers

from products.dms.owners import owner_of
from products.dms.sales.api.serializers import FollowupReadSerializer, QuotationReadSerializer
from products.dms.sales.models import ConfirmedSite, quote_today
from shared.base_models import (
    ItemPlace,
    item_place,
)

from ..models import (
    ASSET_ADDRESS_PARTS,
    AmcFrequency,
    AmcPlan,
    AmcPlanStatus,
    AmcPlanType,
    AmcTenure,
    AppointmentReport,
    AppointmentStatus,
    Asset,
    AssetStatus,
    Complaint,
    MaintenanceSchedule,
    MaintenanceScheduleStatus,
    PreferredTime,
    RaisedVia,
    ReportAttachment,
    RequestPriority,
    RequestStatus,
    RequestType,
    ServiceAppointment,
    ServiceReport,
    ServiceRequest,
    ServiceSchedule,
    SiteServiceProfile,
    WaterReport,
    WorkOrder,
    WorkOrderStatus,
)


class CompanyNameMixin(serializers.Serializer):
    """
    `company_name`: whose report this is -- the name of the unit it belongs
    to, which is the site's dealership, or the organisation itself for a
    head-office site. Printed as the report's heading in place of a fixed name.

    The unit lives in the control database, so names are looked up once per
    unit per response and cached on the root serializer, not once per row.
    """

    company_name = serializers.SerializerMethodField()

    def get_company_name(self, obj) -> str:
        from core.organizations.models import Territory

        cache = self.root.__dict__.setdefault("_unit_names", {})
        territory_id = getattr(obj, "territory_id", None)
        if territory_id not in cache:
            unit = (
                Territory.objects.using("default")
                .select_related("organization")
                .filter(id=territory_id)
                .first()
            )
            # The root (the head office) shows the organisation's name.
            cache[territory_id] = unit.display_name if unit else ""
        return cache[territory_id]


# ---- Site & Profile ---------------------------------------------------------
# (unchanged below until Water Report)

# ---- Site & Profile ---------------------------------------------------------

class SiteServiceProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = SiteServiceProfile
        fields = [
            "id",
            "dc_number",
            "service_type",
            "service_interval_days",
            "last_serviced_date",
            "technician_user_id",
            "technician_display_name",
            "notes",
        ]


class SiteReadSerializer(serializers.ModelSerializer):
    service_profile = SiteServiceProfileSerializer(read_only=True)
    # Read through the enquiry: the order links only that (Sales 2026-11-27).
    # Who the site is for: its enquiry's customer, else its contact (2026-11-30).
    customer_name = serializers.CharField(source="enquiry.party_name", read_only=True)
    # Its enquiry's quotes and any AMC renewal on it (`ConfirmedSite.site_quotes`).
    quotes = QuotationReadSerializer(many=True, read_only=True, source="site_quotes")
    followups = FollowupReadSerializer(many=True, read_only=True, source="enquiry.followups")
    enquiry_id = serializers.UUIDField(read_only=True)
    # The machine quote this site was confirmed on --- its title is the machine.
    confirmed_quote_id = serializers.SerializerMethodField()
    # Annotated by selectors.list_sites(); None when the site has no reports yet.
    last_service_report_date = serializers.DateField(read_only=True, allow_null=True, default=None)

    class Meta:
        model = ConfirmedSite
        fields = [
            "id",
            "enquiry_id",
            "confirmed_quote_id",
            "last_service_report_date",
            "customer_name",
            "site_name",
            "address",
            "pincode",
            "city",
            "state",
            "oc_number",
            "installation_date",
            "service_profile",
            "quotes",
            "followups",
        ]

    def get_confirmed_quote_id(self, obj: ConfirmedSite) -> str | None:
        # The quote that won, read from the quotes themselves (Sales 2026-11-27).
        quote = obj.confirmed_quote
        return str(quote.id) if quote else None


class SiteProfileUpdateSerializer(serializers.Serializer):
    dc_number = serializers.CharField(max_length=100, required=False, allow_blank=True)
    service_type = serializers.CharField(max_length=100, required=False, allow_blank=True)
    service_interval_days = serializers.IntegerField(required=False, allow_null=True)
    last_serviced_date = serializers.DateField(required=False, allow_null=True)
    technician_display_name = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
    )
    notes = serializers.CharField(required=False, allow_blank=True)


# ---- Schedule ---------------------------------------------------------------

class ScheduleReadSerializer(serializers.ModelSerializer):
    # The visit's report, if one was filed for it: the screen offers "File
    # report" without one and "Open report" with one.
    report_id = serializers.SerializerMethodField()
    report_status = serializers.SerializerMethodField()

    class Meta:
        model = ServiceSchedule
        fields = [
            "id",
            "site_id",
            "amc_quote_id",
            "service_type",
            "scheduled_date",
            "scheduled_time",
            "technician_user_id",
            "technician_display_name",
            "assigned_at",
            "status",
            "started_at",
            "completed_at",
            "cancelled_at",
            "cancel_reason",
            "notes",
            "report_id",
            "report_status",
            "history",
        ]

    @staticmethod
    def _report(obj):
        try:
            return obj.service_report
        except ServiceReport.DoesNotExist:
            return None

    def get_report_id(self, obj):
        report = self._report(obj)
        return str(report.id) if report else None

    def get_report_status(self, obj):
        report = self._report(obj)
        return report.status if report else None


class ScheduleCreateUpdateSerializer(serializers.Serializer):
    """
    What booking or editing a visit may send. NO `status` -- a visit moves
    through Cancel and its service report, never by being told what it
    is -- and NO free-text technician: `technician_user_id` names a person,
    checked by the service against the site's own unit.
    """

    site_id = serializers.UUIDField(required=False)  # create only
    amc_quote_id = serializers.UUIDField(required=False, allow_null=True)
    service_type = serializers.CharField(max_length=100, required=False, allow_blank=True)
    scheduled_date = serializers.DateField(required=False)
    scheduled_time = serializers.TimeField(required=False, allow_null=True)
    technician_user_id = serializers.UUIDField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True)


class VisitRescheduleSerializer(serializers.Serializer):
    scheduled_date = serializers.DateField()
    scheduled_time = serializers.TimeField(required=False, allow_null=True)
    technician_user_id = serializers.UUIDField(required=False, allow_null=True)


class VisitCancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=1000)


class UnitPersonSerializer(serializers.Serializer):
    user_id = serializers.UUIDField()
    name = serializers.CharField()
    email = serializers.CharField()


# ---- Service Report ---------------------------------------------------------

class ReportAttachmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReportAttachment
        fields = ["id", "file", "file_name", "file_type", "file_size"]


class ServiceReportReadSerializer(CompanyNameMixin, serializers.ModelSerializer):
    attachments = ReportAttachmentSerializer(many=True, read_only=True)

    class Meta:
        model = ServiceReport
        fields = [
            "id",
            "company_name",
            "site_id",
            "schedule_id",
            "report_code",
            "service_date",
            "technician_user_id",
            "technician_display_name",
            "remarks",
            "service_person_name",
            "service_person_signature",
            "client_name",
            "client_signature",
            "status",
            "client_approval_status",
            "approval_remarks",
            "approved_at",
            "sign_link_token",
            "attachments",
        ]


# ---- Water Report -----------------------------------------------------------

class WaterReportReadSerializer(CompanyNameMixin, serializers.ModelSerializer):
    attachments = ReportAttachmentSerializer(many=True, read_only=True)

    class Meta:
        model = WaterReport
        fields = [
            "id",
            "company_name",
            "site_id",
            "date_tested",
            "technician_display_name",
            "remarks",
            "attachment",
            "attachments",
        ]


# ---- Complaint --------------------------------------------------------------

class ComplaintReadSerializer(CompanyNameMixin, serializers.ModelSerializer):
    attachments = ReportAttachmentSerializer(many=True, read_only=True)

    class Meta:
        model = Complaint
        fields = [
            "id",
            "company_name",
            "site_id",
            "description",
            "priority",
            "status",
            "assigned_service_person_name",
            "assigned_service_person_user_id",
            "assigned_at",
            "attachment",
            "attachments",
            "resolved_at",
            "resolved_by_user_id",
            "resolution_notes",
            "created_at",
            "complainant_user_id",
        ]


class ComplaintStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["IN_PROGRESS", "RESOLVED", "CLOSED", "OPEN"])
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)


# ============================================================================
# Assets (Services -> Assets, 2026-12-01)
# ============================================================================


class AssetWriteSerializer(serializers.Serializer):
    """
    New Asset / Edit asset. Shape and length only: "the item is a goods item",
    "a customer or a contact", "unique serial" and the dates' order are the
    services' rules. The address comes back FLAT (`street1`, ...).
    """

    owner_user_id = serializers.UUIDField(required=False, allow_null=True)
    name = serializers.CharField(max_length=255, allow_blank=True)
    item_id = serializers.UUIDField(allow_null=True)
    serial_number = serializers.CharField(
        max_length=100, required=False, allow_blank=True, allow_null=True
    )
    customer_id = serializers.UUIDField(required=False, allow_null=True)
    contact_id = serializers.UUIDField(required=False, allow_null=True)
    street1 = serializers.CharField(max_length=255, required=False, allow_blank=True)
    street2 = serializers.CharField(max_length=255, required=False, allow_blank=True)
    city = serializers.CharField(max_length=100, required=False, allow_blank=True)
    state = serializers.CharField(max_length=100, required=False, allow_blank=True)
    zip_code = serializers.CharField(max_length=20, required=False, allow_blank=True)
    country = serializers.CharField(max_length=100, required=False, allow_blank=True)
    installed_on = serializers.DateField(required=False, allow_null=True)
    warranty_expires_on = serializers.DateField(required=False, allow_null=True)
    status = serializers.ChoiceField(choices=AssetStatus.choices, required=False)
    notes = serializers.CharField(required=False, allow_blank=True)


class AssetRecordSerializer(serializers.ModelSerializer):
    """
    An asset on Services -> Assets: the machine, which item it is, whose it
    is, where it stands. `in_warranty` is worked out on every read against
    India's today (true / false; null when no expiry is recorded), never stored.
    """

    owner = serializers.SerializerMethodField()
    item = serializers.SerializerMethodField()
    customer = serializers.SerializerMethodField()
    contact = serializers.SerializerMethodField()
    party_name = serializers.CharField(read_only=True)
    address = serializers.SerializerMethodField()
    in_warranty = serializers.SerializerMethodField()
    amc = serializers.SerializerMethodField()

    class Meta:
        model = Asset
        fields = [
            "id",
            "name",
            "item",
            "serial_number",
            "customer",
            "contact",
            "party_name",
            "address",
            "installed_on",
            "warranty_expires_on",
            "in_warranty",
            "amc",
            "status",
            "notes",
            "territory_id",
            "created_at",
            "updated_at",
            "owner",
        ]
        read_only_fields = fields

    def get_amc(self, obj: Asset) -> dict | None:
        """
        ITS AMC (2026-12-04): `asset_amc()`, the plan's number and id only when
        the person may see the plan -- the machine's cover is a fact about the
        machine; the contract is somebody's record.
        """
        from .. import selectors

        amc = selectors.asset_amc(obj)
        if amc is None:
            return None
        seen = _visible_amc_plans(self, [amc["plan_id"]])
        plan = (
            {"id": amc["plan_id"], "amc_no": amc["amc_no"]} if amc["plan_id"] in seen else None
        )
        return {
            "plan": plan,
            "state": amc["state"],
            "plan_type": amc["plan_type"],
            "start_date": amc["start_date"].isoformat(),
            "end_date": amc["end_date"].isoformat(),
        }

    def get_item(self, obj: Asset) -> dict:
        item = obj.item
        return {"id": str(item.id), "name": item.name, "item_code": item.item_code or ""}

    def get_customer(self, obj: Asset) -> dict | None:
        customer = obj.customer
        return {"id": str(customer.id), "name": customer.name} if customer else None

    def get_contact(self, obj: Asset) -> dict | None:
        contact = obj.contact
        return {"id": str(contact.id), "name": contact.name} if contact else None

    def get_address(self, obj: Asset) -> dict:
        return {part: getattr(obj, part) for part in ASSET_ADDRESS_PARTS}

    def get_in_warranty(self, obj: Asset) -> bool | None:
        if obj.warranty_expires_on is None:
            return None
        return quote_today() <= obj.warranty_expires_on

    def get_owner(self, obj) -> dict | None:
        return owner_of(self, obj)


class AssetItemChoiceSerializer(serializers.Serializer):
    """An item the asset form offers: active goods only (the selector's rule)."""

    id = serializers.UUIDField()
    name = serializers.CharField()
    item_code = serializers.SerializerMethodField()
    unit = serializers.CharField()

    def get_item_code(self, obj) -> str:
        return obj.item_code or ""


class AssetCustomerChoiceSerializer(serializers.Serializer):
    """A customer the asset form offers, with the shipping address it fills in."""

    id = serializers.UUIDField()
    name = serializers.CharField()
    shipping_address = serializers.SerializerMethodField()

    def get_shipping_address(self, obj) -> dict:
        return {part: getattr(obj, f"shipping_{part}") for part in ASSET_ADDRESS_PARTS}


class AssetContactChoiceSerializer(serializers.Serializer):
    """A contact the asset form offers, with the customer it brings."""

    id = serializers.UUIDField()
    name = serializers.CharField()
    customer = serializers.SerializerMethodField()

    def get_customer(self, obj) -> dict | None:
        customer = obj.customer
        return {"id": str(customer.id), "name": customer.name} if customer else None


# ============================================================================
# Requests (Services -> Requests, 2026-12-01)
# ============================================================================


class RequestWriteSerializer(serializers.Serializer):
    """
    New Request / Edit request. Shape only: "the assets are the customer's",
    "a customer or an asset" and the status rules are the services'. The
    address comes back FLAT (`street1`, ...). `asset_ids` replaces the list.
    """

    owner_user_id = serializers.UUIDField(required=False, allow_null=True)
    summary = serializers.CharField(max_length=255, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True)
    request_type = serializers.ChoiceField(choices=RequestType.choices, required=False)
    priority = serializers.ChoiceField(choices=RequestPriority.choices, required=False)
    raised_via = serializers.ChoiceField(choices=RaisedVia.choices, required=False)
    customer_id = serializers.UUIDField(required=False, allow_null=True)
    contact_id = serializers.UUIDField(required=False, allow_null=True)
    asset_ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    street1 = serializers.CharField(max_length=255, required=False, allow_blank=True)
    street2 = serializers.CharField(max_length=255, required=False, allow_blank=True)
    city = serializers.CharField(max_length=100, required=False, allow_blank=True)
    state = serializers.CharField(max_length=100, required=False, allow_blank=True)
    zip_code = serializers.CharField(max_length=20, required=False, allow_blank=True)
    country = serializers.CharField(max_length=100, required=False, allow_blank=True)
    due_date = serializers.DateField(required=False, allow_null=True)
    preferred_date = serializers.DateField(required=False, allow_null=True)
    preferred_time = serializers.ChoiceField(choices=PreferredTime.choices, required=False)


class RequestStatusSerializer(serializers.Serializer):
    """Move a request along: In Progress, Completed, Cancelled (with a reason), or back."""

    status = serializers.ChoiceField(choices=RequestStatus.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="")


def _user_names(serializer, user_ids) -> dict[str, str]:
    """
    People's names for the ids given, looked up once per response in the
    control database and kept on the root serializer.
    """
    from core.accounts.models import User

    cache = serializer.root.__dict__.setdefault("_user_names", {})
    wanted = {str(uid) for uid in user_ids if uid and str(uid) not in cache}
    if wanted:
        for user in User.objects.using("default").filter(id__in=wanted):
            cache[str(user.id)] = f"{user.first_name} {user.last_name}".strip() or user.email
    return cache


def _visible_amc_plans(serializer, plan_ids) -> set[str]:
    """Which of these plans the person may see, looked up once per plan per response."""
    cache = serializer.root.__dict__.setdefault("_visible_amc_plans", {})
    wanted = {str(pid) for pid in plan_ids if pid and str(pid) not in cache}
    if wanted:
        rows = AmcPlan.objects.filter(id__in=wanted).values_list("id", flat=True)
        seen = {str(pk) for pk in rows}
        for pid in wanted:
            cache[pid] = pid in seen
    return {pid for pid, ok in cache.items() if ok}


# ---------------------------------------------------------------------------
# AMC types (DMS settings -> Masters -> AMC Types, 2026-12-07)
# ---------------------------------------------------------------------------


def territory_name(serializer, territory_id) -> str:
    """
    A territory's name, looked up once per territory per response (cached on
    the root serializer): the root shows the organisation's name.
    """
    from core.organizations.models import Territory

    cache = serializer.root.__dict__.setdefault("_territory_names", {})
    if territory_id not in cache:
        place = (
            Territory.objects.select_related("organization").filter(id=territory_id).first()
        )
        cache[territory_id] = place.display_name if place else ""
    return cache[territory_id]


def amc_type_documents(serializer, plan_type: AmcPlanType) -> list[dict]:
    """A type's documents with their addresses (Q48: public to whoever has one)."""
    request = serializer.context.get("request")
    return [
        {
            "id": str(doc.id),
            "title": doc.title,
            "url": request.build_absolute_uri(doc.file.url) if request else doc.file.url,
            "created_at": doc.created_at,
        }
        for doc in plan_type.documents.all()
    ]


class AmcTypeWriteSerializer(serializers.Serializer):
    """
    New / Edit AMC Type. Name unique and required: the services' rules.
    `territory_id` is New only (where it is filed; the view checks it is a
    place this person may file at) and IGNORED on Edit: a type never moves.
    """

    territory_id = serializers.UUIDField(required=False, allow_null=True)
    name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    description = serializers.CharField(max_length=255, required=False, allow_blank=True)
    covers_parts = serializers.BooleanField(required=False)
    is_active = serializers.BooleanField(required=False)
    # R4: "Shared with territories", on an organisation type only.
    shared = serializers.BooleanField(required=False)
    clauses = serializers.ListField(
        child=serializers.CharField(allow_blank=True), required=False, allow_null=True
    )


class AmcTypeDocumentWriteSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255, required=False, allow_blank=True)
    file = serializers.FileField()


class AmcTypeRecordSerializer(serializers.ModelSerializer):
    """
    An AMC type on Masters -> AMC Types: its clauses in order, its documents,
    and how many plans are on it (a type in use is made inactive, not deleted).

    WHERE IT IS FILED (2026-12-08): `territory_id`, `territory_name` (the
    organisation's name for the root), `shared`, and `editable` -- False for a
    shared type from a territory, which uses it and may not change it (R4).
    """

    territory_name = serializers.SerializerMethodField()
    editable = serializers.SerializerMethodField()
    clauses = serializers.SerializerMethodField()
    documents = serializers.SerializerMethodField()
    plan_count = serializers.IntegerField(read_only=True, default=0)
    # Quotations and sales orders that name it (Q123): in use, like a plan.
    sales_count = serializers.SerializerMethodField()

    class Meta:
        model = AmcPlanType
        fields = [
            "id",
            "territory_id",
            "territory_name",
            "editable",
            "shared",
            "name",
            "description",
            "covers_parts",
            "is_active",
            "clauses",
            "documents",
            "plan_count",
            "sales_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_territory_name(self, obj: AmcPlanType) -> str:
        return territory_name(self, obj.territory_id)

    def get_sales_count(self, obj: AmcPlanType) -> int:
        return sum(self.context.get("amc_type_use", {}).get(obj.id, (0, 0)))

    def get_editable(self, obj: AmcPlanType) -> bool:
        place = item_place.get()
        if not isinstance(place, ItemPlace):
            return False
        return place.sees_everything or obj.territory_id == place.territory_id

    def get_clauses(self, obj: AmcPlanType) -> list[dict]:
        return [{"id": str(c.id), "text": c.text} for c in obj.clauses.all()]

    def get_documents(self, obj: AmcPlanType) -> list[dict]:
        return amc_type_documents(self, obj)


# ---------------------------------------------------------------------------
# AMC plans (Services -> AMC Plans, 2026-12-04)
# ---------------------------------------------------------------------------


class AmcPlanWriteSerializer(serializers.Serializer):
    """
    New AMC Plan / Edit -- the contract. Shape only: "the assets are the
    customer's", "no double cover", "the customer is fixed" and the period
    rules are the services'. `asset_ids` replaces the list.
    """

    owner_user_id = serializers.UUIDField(required=False, allow_null=True)
    customer_id = serializers.UUIDField(required=False, allow_null=True)
    asset_ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    # The organisation's own type (2026-12-07); its clauses come with it unless
    # `clauses` is sent (the form's edited copy). Clauses sent replace the plan's.
    plan_type_id = serializers.UUIDField(required=False, allow_null=True)
    clauses = serializers.ListField(
        child=serializers.CharField(allow_blank=True), required=False, allow_null=True
    )
    start_date = serializers.DateField(required=False, allow_null=True)
    # How long it runs; the END DATE is worked out, never sent (2026-12-04).
    tenure_months = serializers.ChoiceField(choices=AmcTenure.choices, required=False)
    notes = serializers.CharField(required=False, allow_blank=True)


class AmcPlanStatusSerializer(serializers.Serializer):
    """Cancel a plan (with a reason) or take a cancelled one back."""

    status = serializers.ChoiceField(choices=AmcPlanStatus.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class AmcPlanRecordSerializer(serializers.ModelSerializer):
    """
    An AMC plan on Services -> AMC Plans: the contract, whose it is and the
    assets it covers. `state` (Upcoming / Active / Expired / Cancelled) is worked
    out on every read, on India's date.
    """

    owner = serializers.SerializerMethodField()
    customer = serializers.SerializerMethodField()
    party_name = serializers.CharField(read_only=True)
    assets = serializers.SerializerMethodField()
    plan_type = serializers.SerializerMethodField()
    clauses = serializers.SerializerMethodField()
    documents = serializers.SerializerMethodField()
    state = serializers.SerializerMethodField()
    history = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = AmcPlan
        fields = [
            "id",
            "amc_no",
            "customer",
            "party_name",
            "assets",
            "plan_type",
            "clauses",
            "documents",
            "start_date",
            "tenure_months",
            "end_date",
            "notes",
            "status",
            "state",
            "cancelled_at",
            "cancel_reason",
            "history",
            "territory_id",
            "created_by_name",
            "created_at",
            "updated_at",
            "owner",
        ]
        read_only_fields = fields

    def get_customer(self, obj: AmcPlan) -> dict:
        return {"id": str(obj.customer.id), "name": obj.customer.name}

    def get_assets(self, obj: AmcPlan) -> list[dict]:
        return [
            {
                "id": str(link.asset.id),
                "name": link.asset.name,
                "serial_number": link.asset.serial_number or "",
                "item_name": link.asset.item.name,
            }
            for link in obj.plan_assets.all()
        ]

    def get_plan_type(self, obj: AmcPlan) -> dict:
        return {
            "id": str(obj.plan_type_id),
            "name": obj.plan_type.name,
            "covers_parts": obj.plan_type.covers_parts,
            "is_active": obj.plan_type.is_active,
        }

    def get_clauses(self, obj: AmcPlan) -> list[dict]:
        """The plan's OWN clauses, copied from its type when made."""
        return [{"id": str(c.id), "text": c.text} for c in obj.clauses.all()]

    def get_documents(self, obj: AmcPlan) -> list[dict]:
        """The TYPE's documents (read from it, not copied)."""
        return amc_type_documents(self, obj.plan_type)

    def get_state(self, obj: AmcPlan) -> str:
        from ..services import amc_plan_state

        return amc_plan_state(obj)

    def get_history(self, obj: AmcPlan) -> list[dict]:
        names = _user_names(self, [entry.get("by") for entry in obj.history])
        return [{**entry, "by_name": names.get(entry.get("by"), "")} for entry in obj.history]

    def get_created_by_name(self, obj: AmcPlan) -> str:
        uid = obj.created_by_user_id
        return _user_names(self, [uid]).get(str(uid), "") if uid else ""

    def get_owner(self, obj) -> dict | None:
        return owner_of(self, obj)


class WorkOrderLineSerializer(serializers.Serializer):
    """
    A service or part sent with a work order: the quote's line shape. "Every
    line is an item" (2026-12-03), the item's name, its catalogue price and
    whether it is a service or a part are the services' rules.
    """

    # A line already on the work order is sent with its id and changed in
    # place (2026-12-03), so a service booked on an appointment stays booked.
    id = serializers.UUIDField(required=False)
    product_id = serializers.UUIDField(required=False, allow_null=True)
    description = serializers.CharField(
        max_length=500, required=False, allow_blank=True, default=""
    )
    hsn = serializers.CharField(max_length=20, required=False, allow_blank=True)
    unit = serializers.CharField(max_length=20, required=False, allow_blank=True)
    base_price = serializers.DecimalField(max_digits=12, decimal_places=2, default=0)
    margin = serializers.DecimalField(max_digits=5, decimal_places=2, default=0)
    gst_rate = serializers.DecimalField(max_digits=5, decimal_places=2, default=18)
    quantity = serializers.IntegerField(min_value=1, default=1)


# ---------------------------------------------------------------------------
# Scheduled Maintenance (Services -> Scheduled Maintenance, 2026-12-07)
# ---------------------------------------------------------------------------


class MaintenanceScheduleLineSerializer(WorkOrderLineSerializer):
    """
    A line of the work order template: THE WORK ORDER'S OWN LINE SHAPE (the owner,
    2026-12-07), so the same table writes both. `id` and `base_price` are read
    and ignored -- the template's lines are replaced, and the price is the
    catalogue's.
    """


class MaintenanceScheduleWriteSerializer(serializers.Serializer):
    """
    New Scheduled Maintenance / Edit. Shape only: "a live plan", "the plan's
    asset", "the first visit inside the period", "plan and asset fixed" and
    "every line an active item" are the services'. `items` replaces the lines.
    There is no technician field: the appointment template has none.
    `owner_user_id` (2026-12-08): who the daily run makes each visit's
    work order in the name of -- the creator when not sent; "can see this
    territory" is the services'.
    """

    plan_id = serializers.UUIDField(required=False, allow_null=True)
    owner_user_id = serializers.UUIDField(required=False)
    asset_id = serializers.UUIDField(required=False, allow_null=True)
    frequency = serializers.ChoiceField(choices=AmcFrequency.choices, required=False)
    first_visit_date = serializers.DateField(required=False, allow_null=True)
    summary = serializers.CharField(max_length=255, required=False, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True)
    work_type = serializers.ChoiceField(choices=RequestType.choices, required=False)
    priority = serializers.ChoiceField(choices=RequestPriority.choices, required=False)
    start_time = serializers.TimeField(required=False, allow_null=True)
    end_time = serializers.TimeField(required=False, allow_null=True)
    appointment_notes = serializers.CharField(required=False, allow_blank=True)
    items = MaintenanceScheduleLineSerializer(many=True, required=False)


class MaintenanceVisitActionSerializer(serializers.Serializer):
    """
    A missed visit's action (the owner, 2026-12-08): `make` (with `on_date`,
    when it will happen), `skip` (with a `reason`) or `undo_skip`. Which date is
    missed, and the rest, are the services' rules.
    """

    date = serializers.DateField()
    action = serializers.ChoiceField(choices=["make", "skip", "undo_skip"])
    on_date = serializers.DateField(required=False, allow_null=True)
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class MaintenanceScheduleStatusSerializer(serializers.Serializer):
    """Cancel a schedule (with a reason) or take a cancelled one back."""

    status = serializers.ChoiceField(choices=MaintenanceScheduleStatus.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="")


def _visible_work_orders(serializer, work_order_ids) -> set[str]:
    """Which of these work orders the person may see, looked up once per response."""
    cache = serializer.root.__dict__.setdefault("_visible_work_orders", {})
    wanted = {str(wid) for wid in work_order_ids if wid and str(wid) not in cache}
    if wanted:
        rows = WorkOrder.objects.filter(id__in=wanted).values_list("id", flat=True)
        seen = {str(pk) for pk in rows}
        for wid in wanted:
            cache[wid] = wid in seen
    return {wid for wid, ok in cache.items() if ok}


class MaintenanceScheduleRecordSerializer(serializers.ModelSerializer):
    """
    A schedule on Services -> Scheduled Maintenance: its plan and customer, its
    asset, how often, both templates, and its VISITS -- worked out on every
    read, never stored (the owner, 2026-12-07): each date, and the work order
    made for it if any (named only for somebody who may see that work order;
    `made` says it exists either way). `makes_visits` is false while it or its
    plan is cancelled or the plan has expired; `next_visit` is the next date,
    today or later, with no work order yet.

    A visit is MISSED (Q122, the owner 2026-12-08) when its date has passed
    with no work order while the schedule makes visits: the daily run never
    makes one dated in the past, so a person decides. `owner` is who the
    run makes each work order in the name of.
    """

    plan = serializers.SerializerMethodField()
    customer = serializers.SerializerMethodField()
    asset = serializers.SerializerMethodField()
    start_time = serializers.TimeField(format="%H:%M", allow_null=True)
    end_time = serializers.TimeField(format="%H:%M", allow_null=True)
    items = serializers.SerializerMethodField()
    amount = serializers.SerializerMethodField()
    makes_visits = serializers.SerializerMethodField()
    next_visit = serializers.SerializerMethodField()
    visits = serializers.SerializerMethodField()
    history = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()
    owner = serializers.SerializerMethodField()

    class Meta:
        model = MaintenanceSchedule
        fields = [
            "id",
            "sm_no",
            "plan",
            "customer",
            "asset",
            "frequency",
            "first_visit_date",
            "summary",
            "description",
            "work_type",
            "priority",
            "start_time",
            "end_time",
            "appointment_notes",
            "items",
            "amount",
            "status",
            "makes_visits",
            "next_visit",
            "visits",
            "cancelled_at",
            "cancel_reason",
            "history",
            "territory_id",
            "owner",
            "created_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_owner(self, obj: MaintenanceSchedule) -> dict | None:
        uid = obj.owner_user_id
        if not uid:
            return None
        return {"id": str(uid), "name": _user_names(self, [uid]).get(str(uid), "")}

    def get_plan(self, obj: MaintenanceSchedule) -> dict:
        from ..services import amc_plan_state

        plan = obj.plan
        return {
            "id": str(plan.id),
            "amc_no": plan.amc_no,
            "state": amc_plan_state(plan),
            "start_date": plan.start_date,
            "end_date": plan.end_date,
        }

    def get_customer(self, obj: MaintenanceSchedule) -> dict:
        customer = obj.plan.customer
        return {"id": str(customer.id), "name": customer.name}

    def get_asset(self, obj: MaintenanceSchedule) -> dict:
        asset = obj.asset
        return {
            "id": str(asset.id),
            "name": asset.name,
            "serial_number": asset.serial_number or "",
            "item_name": asset.item.name,
        }

    def get_items(self, obj: MaintenanceSchedule) -> list[dict]:
        """A work order line's shape; the base price and the total are TODAY's catalogue's."""
        return [
            {
                "id": str(line.id),
                "product_id": str(line.product_id),
                "item_name": line.product.name,
                "description": line.description,
                "hsn": line.hsn_code,
                "unit": line.unit,
                "base_price": float(line.product.base_price),
                "margin": float(line.margin),
                "gst_rate": float(line.gst_rate),
                "quantity": line.quantity,
                "line_type": line.line_type,
                "total_amount": float(line.total_amount),
            }
            for line in obj.items.all()
        ]

    def get_amount(self, obj: MaintenanceSchedule) -> float:
        return float(sum((line.total_amount for line in obj.items.all()), 0))

    def get_makes_visits(self, obj: MaintenanceSchedule) -> bool:
        from ..services import schedule_makes_visits

        return schedule_makes_visits(obj)

    def get_next_visit(self, obj: MaintenanceSchedule):
        from ..services import next_maintenance_date

        return next_maintenance_date(obj)

    def get_visits(self, obj: MaintenanceSchedule) -> list[dict]:
        from products.dms.sales.models import quote_today

        from ..services import maintenance_dates, schedule_makes_visits

        today = quote_today()
        live = schedule_makes_visits(obj, today)
        made = {wo.scheduled_for: wo for wo in obj.work_orders.all()}
        skipped = {entry["date"]: entry for entry in obj.skipped_visits}
        skip_names = _user_names(self, [entry.get("by") for entry in obj.skipped_visits])
        visible = _visible_work_orders(self, [wo.id for wo in made.values()])
        visits = []
        for due in maintenance_dates(obj):
            work_order = made.get(due)
            shown = work_order is not None and str(work_order.id) in visible
            skip = skipped.get(due.isoformat())
            visits.append(
                {
                    "date": due,
                    "made": work_order is not None,
                    "missed": live and work_order is None and skip is None and due < today,
                    "skipped": (
                        {
                            "reason": skip["reason"],
                            "by_name": skip_names.get(skip.get("by"), ""),
                            "at": skip["at"],
                        }
                        if skip
                        else None
                    ),
                    "work_order": (
                        {
                            "id": str(work_order.id),
                            "wo_no": work_order.wo_no,
                            "status": work_order.status,
                        }
                        if shown
                        else None
                    ),
                }
            )
        return visits

    def get_history(self, obj: MaintenanceSchedule) -> list[dict]:
        names = _user_names(self, [entry.get("by") for entry in obj.history])
        return [{**entry, "by_name": names.get(entry.get("by"), "")} for entry in obj.history]

    def get_created_by_name(self, obj: MaintenanceSchedule) -> str:
        uid = obj.created_by_user_id
        return _user_names(self, [uid]).get(str(uid), "") if uid else ""


class MaintenancePlanChoiceSerializer(serializers.Serializer):
    """A live plan the schedule form offers, with its customer and period."""

    id = serializers.UUIDField()
    amc_no = serializers.CharField()
    customer = serializers.SerializerMethodField()
    start_date = serializers.DateField()
    end_date = serializers.DateField()

    def get_customer(self, obj) -> dict:
        return {"id": str(obj.customer.id), "name": obj.customer.name}


class RequestRecordSerializer(serializers.ModelSerializer):
    """
    A request on Services -> Requests. `is_overdue` is worked out on every read
    (an open request whose due date has passed, on India's date); `history`
    names who made each move.
    """

    owner = serializers.SerializerMethodField()
    customer = serializers.SerializerMethodField()
    contact = serializers.SerializerMethodField()
    party_name = serializers.CharField(read_only=True)
    assets = serializers.SerializerMethodField()
    address = serializers.SerializerMethodField()
    is_overdue = serializers.SerializerMethodField()
    history = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()
    # ITS WORK ORDER (2026-12-02): the live one (not cancelled), if any.
    work_order = serializers.SerializerMethodField()

    class Meta:
        model = ServiceRequest
        fields = [
            "id",
            "request_no",
            "summary",
            "description",
            "request_type",
            "priority",
            "raised_via",
            "customer",
            "contact",
            "party_name",
            "assets",
            "address",
            "due_date",
            "preferred_date",
            "preferred_time",
            "status",
            "is_overdue",
            "completed_at",
            "cancelled_at",
            "cancel_reason",
            "history",
            "work_order",
            "territory_id",
            "created_by_name",
            "created_at",
            "updated_at",
            "owner",
        ]
        read_only_fields = fields

    def get_work_order(self, obj: ServiceRequest) -> dict | None:
        live = [wo for wo in obj.work_orders.all() if wo.status != WorkOrderStatus.CANCELLED]
        if not live:
            return None
        wo = live[0]
        return {"id": str(wo.id), "wo_no": wo.wo_no, "status": wo.status}

    def get_customer(self, obj: ServiceRequest) -> dict | None:
        customer = obj.customer
        return {"id": str(customer.id), "name": customer.name} if customer else None

    def get_contact(self, obj: ServiceRequest) -> dict | None:
        contact = obj.contact
        return {"id": str(contact.id), "name": contact.name} if contact else None

    def get_assets(self, obj: ServiceRequest) -> list[dict]:
        return [
            {
                "id": str(link.asset.id),
                "name": link.asset.name,
                "serial_number": link.asset.serial_number or "",
                "item_name": link.asset.item.name,
            }
            for link in obj.request_assets.all()
        ]

    def get_address(self, obj: ServiceRequest) -> dict:
        return {part: getattr(obj, part) for part in ASSET_ADDRESS_PARTS}

    def get_is_overdue(self, obj: ServiceRequest) -> bool:
        open_ = obj.status in (RequestStatus.NEW, RequestStatus.IN_PROGRESS)
        return bool(open_ and obj.due_date and obj.due_date < quote_today())

    def get_history(self, obj: ServiceRequest) -> list[dict]:
        names = _user_names(self, [entry.get("by") for entry in obj.history])
        return [{**entry, "by_name": names.get(entry.get("by"), "")} for entry in obj.history]

    def get_created_by_name(self, obj: ServiceRequest) -> str:
        uid = obj.created_by_user_id
        return _user_names(self, [uid]).get(str(uid), "") if uid else ""

    def get_owner(self, obj) -> dict | None:
        return owner_of(self, obj)


class WorkOrderWriteSerializer(serializers.Serializer):
    """
    New Work Order / Edit work order. Shape only: "the assets are the
    customer's", "a converted one keeps its customer" and the status rules are
    the services'. The address comes back FLAT; `asset_ids` and `items` replace
    their lists.
    """

    owner_user_id = serializers.UUIDField(required=False, allow_null=True)
    summary = serializers.CharField(max_length=255, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True)
    work_type = serializers.ChoiceField(choices=RequestType.choices, required=False)
    priority = serializers.ChoiceField(choices=RequestPriority.choices, required=False)
    customer_id = serializers.UUIDField(required=False, allow_null=True)
    contact_id = serializers.UUIDField(required=False, allow_null=True)
    asset_ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    street1 = serializers.CharField(max_length=255, required=False, allow_blank=True)
    street2 = serializers.CharField(max_length=255, required=False, allow_blank=True)
    city = serializers.CharField(max_length=100, required=False, allow_blank=True)
    state = serializers.CharField(max_length=100, required=False, allow_blank=True)
    zip_code = serializers.CharField(max_length=20, required=False, allow_blank=True)
    country = serializers.CharField(max_length=100, required=False, allow_blank=True)
    due_date = serializers.DateField(required=False, allow_null=True)
    preferred_date = serializers.DateField(required=False, allow_null=True)
    preferred_time = serializers.ChoiceField(choices=PreferredTime.choices, required=False)
    items = WorkOrderLineSerializer(many=True, required=False)


class WorkOrderStatusSerializer(serializers.Serializer):
    """Move a work order along: In Progress, Completed, Cancelled (with a reason), or back."""

    status = serializers.ChoiceField(choices=WorkOrderStatus.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class WorkOrderRecordSerializer(serializers.ModelSerializer):
    """
    A work order on Services -> Work Orders: the job, whose it is, where, its
    request, its services & parts with their amounts, and its history.
    `is_overdue` is worked out on every read (an open one past its due date,
    on India's date).
    """

    owner = serializers.SerializerMethodField()
    request = serializers.SerializerMethodField()
    customer = serializers.SerializerMethodField()
    contact = serializers.SerializerMethodField()
    party_name = serializers.CharField(read_only=True)
    assets = serializers.SerializerMethodField()
    address = serializers.SerializerMethodField()
    items = serializers.SerializerMethodField()
    amount = serializers.SerializerMethodField()
    is_overdue = serializers.SerializerMethodField()
    history = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = WorkOrder
        fields = [
            "id",
            "wo_no",
            "request",
            "summary",
            "description",
            "work_type",
            "priority",
            "customer",
            "contact",
            "party_name",
            "assets",
            "address",
            "due_date",
            "preferred_date",
            "preferred_time",
            "items",
            "amount",
            "status",
            "is_overdue",
            "completed_at",
            "cancelled_at",
            "cancel_reason",
            "history",
            "territory_id",
            "created_by_name",
            "created_at",
            "updated_at",
            "owner",
        ]
        read_only_fields = fields

    def get_request(self, obj: WorkOrder) -> dict | None:
        req = obj.request
        return {"id": str(req.id), "request_no": req.request_no} if req else None

    def get_customer(self, obj: WorkOrder) -> dict:
        return {"id": str(obj.customer.id), "name": obj.customer.name}

    def get_contact(self, obj: WorkOrder) -> dict | None:
        contact = obj.contact
        return {"id": str(contact.id), "name": contact.name} if contact else None

    def get_assets(self, obj: WorkOrder) -> list[dict]:
        return [
            {
                "id": str(link.asset.id),
                "name": link.asset.name,
                "serial_number": link.asset.serial_number or "",
                "item_name": link.asset.item.name,
            }
            for link in obj.work_order_assets.all()
        ]

    def get_address(self, obj: WorkOrder) -> dict:
        return {part: getattr(obj, part) for part in ASSET_ADDRESS_PARTS}

    def get_items(self, obj: WorkOrder) -> list[dict]:
        return [
            {
                "id": str(line.id),
                "product_id": str(line.product_id) if line.product_id else None,
                "item_name": line.item_name,
                "description": line.description,
                "hsn": line.hsn_code,
                "unit": line.unit,
                "base_price": float(line.locked_base_price),
                "margin": float(line.locked_margin),
                "gst_rate": float(line.locked_gst_rate),
                "quantity": line.quantity,
                "line_type": line.line_type,
                "total_amount": float(line.total_amount),
            }
            for line in obj.items.all()
        ]

    def get_amount(self, obj: WorkOrder) -> float:
        return float(sum((line.total_amount for line in obj.items.all()), 0))

    def get_is_overdue(self, obj: WorkOrder) -> bool:
        open_ = obj.status in (WorkOrderStatus.NEW, WorkOrderStatus.IN_PROGRESS)
        return bool(open_ and obj.due_date and obj.due_date < quote_today())

    def get_history(self, obj: WorkOrder) -> list[dict]:
        names = _user_names(self, [entry.get("by") for entry in obj.history])
        return [{**entry, "by_name": names.get(entry.get("by"), "")} for entry in obj.history]

    def get_created_by_name(self, obj: WorkOrder) -> str:
        uid = obj.created_by_user_id
        return _user_names(self, [uid]).get(str(uid), "") if uid else ""

    def get_owner(self, obj) -> dict | None:
        return owner_of(self, obj)


class RequestAssetChoiceSerializer(serializers.Serializer):
    """An asset the request form offers, with whose it is and where it stands."""

    id = serializers.UUIDField()
    name = serializers.CharField()
    serial_number = serializers.SerializerMethodField()
    item_name = serializers.CharField(source="item.name")
    customer = serializers.SerializerMethodField()
    contact = serializers.SerializerMethodField()
    address = serializers.SerializerMethodField()

    def get_serial_number(self, obj) -> str:
        return obj.serial_number or ""

    def get_customer(self, obj) -> dict | None:
        customer = obj.customer
        return {"id": str(customer.id), "name": customer.name} if customer else None

    def get_contact(self, obj) -> dict | None:
        contact = obj.contact
        return {"id": str(contact.id), "name": contact.name} if contact else None

    def get_address(self, obj) -> dict:
        return {part: getattr(obj, part) for part in ASSET_ADDRESS_PARTS}


# ---------------------------------------------------------------------------
# Service appointments (Services -> Service Appointments, 2026-12-03)
# ---------------------------------------------------------------------------


class AppointmentWriteSerializer(serializers.Serializer):
    """
    Edit an appointment: only what is sent changes. Shape only: "the
    technician is placed at the work order's territory or under it", "a
    service on one appointment at a time", the date and times are the
    services' rules. `line_ids` replaces its services.
    """

    # Null: UNASSIGNED (2026-12-07), filled in later.
    owner_user_id = serializers.UUIDField(required=False, allow_null=True)
    technician_user_id = serializers.UUIDField(required=False, allow_null=True)
    line_ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    scheduled_date = serializers.DateField(required=False)
    start_time = serializers.TimeField(required=False)
    end_time = serializers.TimeField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True)


class AppointmentCreateSerializer(AppointmentWriteSerializer):
    """New appointment: for one work order, which never changes afterwards."""

    work_order_id = serializers.UUIDField()


class AppointmentStatusSerializer(serializers.Serializer):
    """Move an appointment along: start, complete, cancel (with a reason), or take back."""

    status = serializers.ChoiceField(choices=AppointmentStatus.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class AppointmentRecordSerializer(serializers.Serializer):
    """
    An appointment on Services -> Service Appointments: the visit, what it is
    for (its work order's number, summary, customer, assets and address, read
    from the work order), its technician by name, the services it does, and
    its history. `is_overdue` (still open, its date passed, on India's date)
    is worked out on every read.
    """

    owner = serializers.SerializerMethodField()
    id = serializers.UUIDField()
    sa_no = serializers.CharField()
    work_order = serializers.SerializerMethodField()
    customer = serializers.SerializerMethodField()
    assets = serializers.SerializerMethodField()
    address = serializers.SerializerMethodField()
    scheduled_date = serializers.DateField()
    start_time = serializers.TimeField(format="%H:%M")
    end_time = serializers.TimeField(format="%H:%M")
    technician = serializers.SerializerMethodField()
    notes = serializers.CharField()
    services = serializers.SerializerMethodField()
    status = serializers.CharField()
    is_overdue = serializers.SerializerMethodField()
    started_at = serializers.DateTimeField(allow_null=True)
    completed_at = serializers.DateTimeField(allow_null=True)
    cancelled_at = serializers.DateTimeField(allow_null=True)
    cancel_reason = serializers.CharField()
    history = serializers.SerializerMethodField()
    report = serializers.SerializerMethodField()
    territory_id = serializers.UUIDField()
    created_by_name = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()

    def get_report(self, obj: ServiceAppointment) -> dict | None:
        """
        ITS SERVICE REPORT, if written (2026-12-08): a visit is completed by
        signing it, so the appointment's screens open it from here. A report is
        seen like its appointment.
        """
        try:
            report = obj.report
        except AppointmentReport.DoesNotExist:
            return None
        return {"id": str(report.id), "sr_no": report.sr_no, "status": report.status}

    def get_work_order(self, obj: ServiceAppointment) -> dict:
        work_order = obj.work_order
        return {
            "id": str(work_order.id),
            "wo_no": work_order.wo_no,
            "summary": work_order.summary,
            "status": work_order.status,
        }

    def get_customer(self, obj: ServiceAppointment) -> dict:
        customer = obj.work_order.customer
        return {"id": str(customer.id), "name": customer.name}

    def get_assets(self, obj: ServiceAppointment) -> list[dict]:
        return [
            {
                "id": str(link.asset.id),
                "name": link.asset.name,
                "serial_number": link.asset.serial_number or "",
                "item_name": link.asset.item.name,
            }
            for link in obj.work_order.work_order_assets.all()
        ]

    def get_address(self, obj: ServiceAppointment) -> dict:
        return {part: getattr(obj.work_order, part) for part in ASSET_ADDRESS_PARTS}

    def get_technician(self, obj: ServiceAppointment) -> dict | None:
        """Who goes; None while UNASSIGNED (2026-12-07)."""
        if not obj.technician_user_id:
            return None
        uid = str(obj.technician_user_id)
        return {"id": uid, "name": _user_names(self, [uid]).get(uid, "")}

    def get_services(self, obj: ServiceAppointment) -> list[dict]:
        return [
            {
                "id": str(link.work_order_item.id),
                "item_name": link.work_order_item.item_name,
                "description": link.work_order_item.description,
                "quantity": link.work_order_item.quantity,
                "unit": link.work_order_item.unit,
            }
            for link in obj.lines.all()
        ]

    def get_is_overdue(self, obj: ServiceAppointment) -> bool:
        open_ = obj.status in (AppointmentStatus.SCHEDULED, AppointmentStatus.IN_PROGRESS)
        return bool(open_ and obj.scheduled_date < quote_today())

    def get_history(self, obj: ServiceAppointment) -> list[dict]:
        names = _user_names(self, [entry.get("by") for entry in obj.history])
        return [{**entry, "by_name": names.get(entry.get("by"), "")} for entry in obj.history]

    def get_created_by_name(self, obj: ServiceAppointment) -> str:
        uid = obj.created_by_user_id
        return _user_names(self, [uid]).get(str(uid), "") if uid else ""

    def get_owner(self, obj) -> dict | None:
        return owner_of(self, obj)


class AppointmentWorkOrderChoiceSerializer(serializers.Serializer):
    """An open work order the appointment form offers."""

    id = serializers.UUIDField()
    wo_no = serializers.CharField()
    summary = serializers.CharField()
    status = serializers.CharField()
    customer = serializers.SerializerMethodField()

    def get_customer(self, obj) -> dict:
        return {"id": str(obj.customer.id), "name": obj.customer.name}


# ---------------------------------------------------------------------------
# Service reports (Services -> Service Reports, 2026-12-08)
# ---------------------------------------------------------------------------


def _signature_from_data_url(value: str):
    """
    A signature pad's PNG / JPEG as a data URL -> a file. Shape only: that it IS
    a picture, and small enough, is the services' (`_checked_image()`), which
    read its bytes. SVG and anything else are refused here already.
    """
    import base64
    import binascii

    from django.core.files.base import ContentFile

    for prefix, ext in (("data:image/png;base64,", "png"), ("data:image/jpeg;base64,", "jpg")):
        if value.startswith(prefix):
            try:
                data = base64.b64decode(value[len(prefix):], validate=True)
            except (binascii.Error, ValueError) as error:
                raise serializers.ValidationError("The signature could not be read.") from error
            return ContentFile(data, name=f"signature.{ext}")
    raise serializers.ValidationError("The signature must be a PNG or JPEG picture.")


class SignatureField(serializers.CharField):
    """A signature, sent as a data URL; read as a file (see `_signature_from_data_url`)."""

    def to_internal_value(self, data):
        return _signature_from_data_url(super().to_internal_value(data))


class AppointmentReportCreateSerializer(serializers.Serializer):
    appointment_id = serializers.UUIDField()


class AppointmentReportLineSerializer(serializers.Serializer):
    """A line as the form sends it: an item, or a copied line kept by its `id`."""

    id = serializers.UUIDField(required=False, allow_null=True)
    product_id = serializers.UUIDField(required=False, allow_null=True)
    quantity = serializers.IntegerField(min_value=0)
    description = serializers.CharField(max_length=500, required=False, allow_blank=True)


class AppointmentReportWriteSerializer(serializers.Serializer):
    """Edit a draft: findings, remarks, and the lines (`items` replaces them)."""

    owner_user_id = serializers.UUIDField(required=False, allow_null=True)
    findings = serializers.CharField(required=False, allow_blank=True)
    remarks = serializers.CharField(required=False, allow_blank=True)
    items = AppointmentReportLineSerializer(many=True, required=False)


class AppointmentReportSignSerializer(serializers.Serializer):
    """
    Sign ON THE DEVICE: `as` technician (first) or customer (with the name of
    the person signing for the customer).
    """

    signer = serializers.ChoiceField(choices=["technician", "customer"])
    signature = SignatureField()
    customer_name = serializers.CharField(max_length=255, required=False, allow_blank=True)


class AppointmentReportReopenSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class AppointmentReportPhotoSerializer(serializers.Serializer):
    file = serializers.FileField()
    caption = serializers.CharField(max_length=255, required=False, allow_blank=True)


class PublicSignSerializer(serializers.Serializer):
    """The customer signing through the link: their name and signature."""

    customer_name = serializers.CharField(max_length=255)
    signature = SignatureField()


def _report_line(line) -> dict:
    return {
        "id": str(line.id),
        "product_id": str(line.product_id) if line.product_id else None,
        "item_name": line.item_name,
        "line_type": line.line_type,
        "quantity": line.quantity,
        "description": line.description,
    }


class AppointmentReportRecordSerializer(serializers.ModelSerializer):
    """
    A service report on Services -> Service Reports (2026-12-08): the visit it
    records (appointment, work order, customer, assets, address, technician,
    when), findings, remarks, lines, photos and the two signatures.

    FILES HAVE NO ADDRESS OF THEIR OWN (Q48): photos and signatures are named by
    THIS API's checked download (`files_base` in the context), fetched with the
    person's sign-in -- never a /media/ address. The SIGN LINK itself is shown
    only to somebody who may send it (`you.send_sign_link`), while it is valid.
    """

    owner = serializers.SerializerMethodField()
    appointment = serializers.SerializerMethodField()
    work_order = serializers.SerializerMethodField()
    customer = serializers.SerializerMethodField()
    assets = serializers.SerializerMethodField()
    address = serializers.SerializerMethodField()
    technician = serializers.SerializerMethodField()
    items = serializers.SerializerMethodField()
    photos = serializers.SerializerMethodField()
    technician_signature = serializers.SerializerMethodField()
    customer_signature = serializers.SerializerMethodField()
    sign_link = serializers.SerializerMethodField()
    you = serializers.SerializerMethodField()
    history = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = AppointmentReport
        fields = [
            "id",
            "sr_no",
            "status",
            "appointment",
            "work_order",
            "customer",
            "assets",
            "address",
            "technician",
            "findings",
            "remarks",
            "items",
            "photos",
            "technician_signature",
            "customer_name",
            "customer_signature",
            "customer_signed_via",
            "sign_link",
            "you",
            "history",
            "territory_id",
            "created_by_name",
            "created_at",
            "updated_at",
            "owner",
        ]
        read_only_fields = fields

    def _files(self, obj) -> str:
        return f"{self.context['files_base']}/{obj.id}/files"

    def get_appointment(self, obj) -> dict:
        a = obj.appointment
        return {
            "id": str(a.id),
            "sa_no": a.sa_no,
            "status": a.status,
            "scheduled_date": a.scheduled_date,
            "start_time": a.start_time.strftime("%H:%M") if a.start_time else None,
            "end_time": a.end_time.strftime("%H:%M") if a.end_time else None,
            "started_at": a.started_at,
            "completed_at": a.completed_at,
        }

    def get_work_order(self, obj) -> dict:
        wo = obj.appointment.work_order
        return {"id": str(wo.id), "wo_no": wo.wo_no, "summary": wo.summary, "status": wo.status}

    def get_customer(self, obj) -> dict:
        customer = obj.appointment.work_order.customer
        return {"id": str(customer.id), "name": customer.name}

    def get_assets(self, obj) -> list[dict]:
        return [
            {
                "id": str(link.asset.id),
                "name": link.asset.name,
                "serial_number": link.asset.serial_number or "",
                "item_name": link.asset.item.name,
            }
            for link in obj.appointment.work_order.work_order_assets.all()
        ]

    def get_address(self, obj) -> dict:
        return {part: getattr(obj.appointment.work_order, part) for part in ASSET_ADDRESS_PARTS}

    def get_technician(self, obj) -> dict | None:
        uid = obj.appointment.technician_user_id
        if not uid:
            return None
        return {"id": str(uid), "name": _user_names(self, [str(uid)]).get(str(uid), "")}

    def get_items(self, obj) -> list[dict]:
        return [_report_line(line) for line in obj.items.all()]

    def get_photos(self, obj) -> list[dict]:
        return [
            {
                "id": str(photo.id),
                "caption": photo.caption,
                "url": f"{self._files(obj)}/photo/{photo.id}/",
                "created_at": photo.created_at,
            }
            for photo in obj.photos.all()
        ]

    def get_technician_signature(self, obj) -> dict | None:
        if not obj.technician_signature:
            return None
        uid = str(obj.technician_signed_by_user_id or "")
        return {
            "url": f"{self._files(obj)}/technician-signature/",
            "signed_at": obj.technician_signed_at,
            "signed_by_name": _user_names(self, [uid]).get(uid, "") if uid else "",
        }

    def get_customer_signature(self, obj) -> dict | None:
        if not obj.customer_signature:
            return None
        return {
            "url": f"{self._files(obj)}/customer-signature/",
            "signed_at": obj.customer_signed_at,
        }

    def get_sign_link(self, obj) -> dict | None:
        from django.conf import settings
        from django.utils import timezone

        if not self._you(obj)["send_sign_link"] or not obj.sign_token:
            return None
        if not obj.sign_token_expires_at or obj.sign_token_expires_at <= timezone.now():
            return None
        base = (settings.FRONTEND_BASE_URL or "").rstrip("/")
        return {
            "url": f"{base}/sign/{self.context['org_slug']}/{obj.sign_token}",
            "expires_at": obj.sign_token_expires_at,
        }

    def _you(self, obj) -> dict:
        """
        WHAT THE PERSON ASKING MAY DO TO THIS REPORT (2026-12-09), so a screen
        greys the rest: sign (as the technician, or hand the device to the
        customer) only on THEIR OWN visit; send the sign link on their own or on
        the visit of somebody below them. The `sign` permission is needed for
        both. The services check the same rules.
        """
        from products.dms.site_services import services

        may_sign = bool(self.context.get("may_sign"))
        user_id = self.context.get("user_id")
        return {
            "sign": may_sign and services.is_the_technician(obj, user_id),
            "send_sign_link": may_sign and services.may_send_sign_link(obj, user_id),
        }

    def get_you(self, obj) -> dict:
        return self._you(obj)

    def get_history(self, obj) -> list[dict]:
        names = _user_names(self, [entry.get("by") for entry in obj.history])
        return [{**entry, "by_name": names.get(entry.get("by"), "")} for entry in obj.history]

    def get_created_by_name(self, obj) -> str:
        uid = obj.created_by_user_id
        return _user_names(self, [uid]).get(str(uid), "") if uid else ""

    def get_owner(self, obj) -> dict | None:
        return owner_of(self, obj)


class PublicAppointmentReportSerializer(serializers.ModelSerializer):
    """
    What the SIGN LINK shows the customer (2026-12-08): the report to sign --
    who, what, where, the lines, the photos and the technician's signature --
    and nothing internal (no ids but the photos', no history, no territory).
    Files through the link's own download (`files_base`).
    """

    organisation = serializers.SerializerMethodField()
    visit = serializers.SerializerMethodField()
    items = serializers.SerializerMethodField()
    photos = serializers.SerializerMethodField()
    technician_signature = serializers.SerializerMethodField()

    class Meta:
        model = AppointmentReport
        fields = [
            "sr_no",
            "organisation",
            "visit",
            "findings",
            "remarks",
            "items",
            "photos",
            "technician_signature",
            "sign_token_expires_at",
        ]
        read_only_fields = fields

    def get_organisation(self, obj) -> str:
        return self.context["organisation_name"]

    def get_visit(self, obj) -> dict:
        a = obj.appointment
        wo = a.work_order
        uid = str(a.technician_user_id or "")
        return {
            "customer": wo.customer.name,
            "summary": wo.summary,
            "date": a.scheduled_date,
            "assets": [link.asset.name for link in wo.work_order_assets.all()],
            "address": {part: getattr(wo, part) for part in ASSET_ADDRESS_PARTS},
            "technician": _user_names(self, [uid]).get(uid, "") if uid else "",
        }

    def get_items(self, obj) -> list[dict]:
        return [
            {k: v for k, v in _report_line(line).items() if k not in ("id", "product_id")}
            for line in obj.items.all()
        ]

    def get_photos(self, obj) -> list[dict]:
        base = self.context["files_base"]
        return [
            {"caption": photo.caption, "url": f"{base}/photo/{photo.id}/"}
            for photo in obj.photos.all()
        ]

    def get_technician_signature(self, obj) -> dict | None:
        if not obj.technician_signature:
            return None
        return {
            "url": f"{self.context['files_base']}/technician-signature/",
            "signed_at": obj.technician_signed_at,
        }
