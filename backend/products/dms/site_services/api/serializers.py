"""
Serializers for Site Services.
"""

from rest_framework import serializers

from products.dms.sales.api.serializers import FollowupReadSerializer, QuotationReadSerializer
from products.dms.sales.models import ConfirmedSite, quote_today

from ..models import (
    ASSET_ADDRESS_PARTS,
    Asset,
    AssetStatus,
    Complaint,
    ReportAttachment,
    ServiceReport,
    ServiceSchedule,
    SiteServiceProfile,
    WaterReport,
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
    # Who the site is for: its enquiry's company, else its contact (2026-11-30).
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
    "a company or a contact", "unique serial" and the dates' order are the
    services' rules. The address comes back FLAT (`street1`, ...).
    """

    name = serializers.CharField(max_length=255, allow_blank=True)
    item_id = serializers.UUIDField(allow_null=True)
    serial_number = serializers.CharField(
        max_length=100, required=False, allow_blank=True, allow_null=True
    )
    company_id = serializers.UUIDField(required=False, allow_null=True)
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

    item = serializers.SerializerMethodField()
    company = serializers.SerializerMethodField()
    contact = serializers.SerializerMethodField()
    party_name = serializers.CharField(read_only=True)
    address = serializers.SerializerMethodField()
    in_warranty = serializers.SerializerMethodField()

    class Meta:
        model = Asset
        fields = [
            "id",
            "name",
            "item",
            "serial_number",
            "company",
            "contact",
            "party_name",
            "address",
            "installed_on",
            "warranty_expires_on",
            "in_warranty",
            "status",
            "notes",
            "territory_id",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_item(self, obj: Asset) -> dict:
        item = obj.item
        return {"id": str(item.id), "name": item.name, "item_code": item.item_code or ""}

    def get_company(self, obj: Asset) -> dict | None:
        company = obj.company
        return {"id": str(company.id), "name": company.name} if company else None

    def get_contact(self, obj: Asset) -> dict | None:
        contact = obj.contact
        return {"id": str(contact.id), "name": contact.name} if contact else None

    def get_address(self, obj: Asset) -> dict:
        return {part: getattr(obj, part) for part in ASSET_ADDRESS_PARTS}

    def get_in_warranty(self, obj: Asset) -> bool | None:
        if obj.warranty_expires_on is None:
            return None
        return quote_today() <= obj.warranty_expires_on


class AssetItemChoiceSerializer(serializers.Serializer):
    """An item the asset form offers: active goods only (the selector's rule)."""

    id = serializers.UUIDField()
    name = serializers.CharField()
    item_code = serializers.SerializerMethodField()
    unit = serializers.CharField()

    def get_item_code(self, obj) -> str:
        return obj.item_code or ""


class AssetCompanyChoiceSerializer(serializers.Serializer):
    """A company the asset form offers, with the shipping address it fills in."""

    id = serializers.UUIDField()
    name = serializers.CharField()
    shipping_address = serializers.SerializerMethodField()

    def get_shipping_address(self, obj) -> dict:
        return {part: getattr(obj, f"shipping_{part}") for part in ASSET_ADDRESS_PARTS}


class AssetContactChoiceSerializer(serializers.Serializer):
    """A contact the asset form offers, with the company it brings."""

    id = serializers.UUIDField()
    name = serializers.CharField()
    company = serializers.SerializerMethodField()

    def get_company(self, obj) -> dict | None:
        company = obj.company
        return {"id": str(company.id), "name": company.name} if company else None
