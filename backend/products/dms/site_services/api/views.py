
import uuid
from typing import ClassVar

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from config.private_files import private_file_response
from core.api import TenantAPIView, home_for
from core.organizations.models import Organization
from core.organizations.selectors import (
    dms_people_for_territory,
    dms_people_seeing_territory,
    permissions_for,
    resolve_territories_with_ancestors,
)
from products.dms.item_places import picker_fit
from products.dms.owners import owner_choices, territory_of, with_checked_owner
from products.dms.sales.api.serializers import ProductPresetReadSerializer
from shared.base_models import (
    allowed_territories,
    closed_territories,
    people_scope,
    territory_scope,
)
from shared.exceptions import ConflictError

from .. import selectors, services
from ..models import (
    AmcPlan,
    AmcPlanStatus,
    AmcPlanType,
    AppointmentReport,
    AppointmentStatus,
    Asset,
    MaintenanceScheduleStatus,
    RequestStatus,
    ServiceAppointment,
    ServiceReport,
    ServiceRequest,
    WorkOrder,
    WorkOrderStatus,
)
from .serializers import (
    AmcPlanRecordSerializer,
    AmcPlanStatusSerializer,
    AmcPlanWriteSerializer,
    AmcTypeDocumentWriteSerializer,
    AmcTypeRecordSerializer,
    AmcTypeWriteSerializer,
    AppointmentCreateSerializer,
    AppointmentRecordSerializer,
    AppointmentReportCreateSerializer,
    AppointmentReportPhotoSerializer,
    AppointmentReportRecordSerializer,
    AppointmentReportReopenSerializer,
    AppointmentReportSignSerializer,
    AppointmentReportWriteSerializer,
    AppointmentStatusSerializer,
    AppointmentWorkOrderChoiceSerializer,
    AppointmentWriteSerializer,
    AssetContactChoiceSerializer,
    AssetCustomerChoiceSerializer,
    AssetItemChoiceSerializer,
    AssetRecordSerializer,
    AssetWriteSerializer,
    ComplaintReadSerializer,
    ComplaintStatusSerializer,
    MaintenancePlanChoiceSerializer,
    MaintenanceScheduleRecordSerializer,
    MaintenanceScheduleStatusSerializer,
    MaintenanceScheduleWriteSerializer,
    MaintenanceVisitActionSerializer,
    PublicAppointmentReportSerializer,
    PublicSignSerializer,
    RequestAssetChoiceSerializer,
    RequestRecordSerializer,
    RequestStatusSerializer,
    RequestWriteSerializer,
    ScheduleCreateUpdateSerializer,
    ScheduleReadSerializer,
    ServiceReportReadSerializer,
    SiteProfileUpdateSerializer,
    SiteReadSerializer,
    UnitPersonSerializer,
    VisitCancelSerializer,
    VisitRescheduleSerializer,
    WaterReportReadSerializer,
    WorkOrderRecordSerializer,
    WorkOrderStatusSerializer,
    WorkOrderWriteSerializer,
)

#: Holding either of these means managing visits: seeing every visit in the
#: units one can see, and assigning them. Anyone else sees only the visits
#: assigned to them. Which roles grant these is set in Administration.
# The old Site Services gates moved onto surviving codes when the car-dealer
# permissions went (`permissions/0050`, 2026-12-17): appointments ->
# Service Appointments, job cards -> sales orders (a site is a confirmed
# order) and Service Reports.
VISIT_MANAGER_PERMISSIONS = frozenset(
    {"dms.service_appointment.create", "dms.service_appointment.update"}
)


def manages_visits(view: TenantAPIView) -> bool:
    # The owner and Organization Admins (C89) -- `Membership.role` is gone.
    if view.is_org_admin:
        return True
    return bool(permissions_for(view.membership) & VISIT_MANAGER_PERMISSIONS)


#: Holding this means managing complaints: assigning them and seeing all.
#: Everybody else sees the ones assigned to them or raised by them.
COMPLAINT_MANAGER_PERMISSION = "dms.ticket.assign"


def manages_complaints(view: TenantAPIView) -> bool:
    # The owner and Organization Admins (C89) -- `Membership.role` is gone.
    if view.is_org_admin:
        return True
    return COMPLAINT_MANAGER_PERMISSION in permissions_for(view.membership)


def _kept_attachment_ids(request: Request) -> list[str] | None:
    """
    Every kept attachment id, or None if the form sent no list at all.

    `request.data.dict()` keeps only the LAST value of a repeated key, so an
    edit with several attachments used to delete all but one of them.
    """
    if hasattr(request.data, "getlist"):
        if "kept_attachment_ids" not in request.data:
            return None
        return [v for v in request.data.getlist("kept_attachment_ids") if v]
    value = request.data.get("kept_attachment_ids")
    if value is None:
        return None
    return value if isinstance(value, list) else [value]


class SiteListView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.order.view"]

    def get(self, request: Request, org_slug: str) -> Response:
        sites = selectors.list_sites()
        return Response(SiteReadSerializer(sites, many=True).data)


class SiteProfileUpdateView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.order.update"]

    def patch(self, request: Request, org_slug: str, pk: str) -> Response:
        payload = SiteProfileUpdateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.update_site_profile(
            site_id=pk,
            **payload.validated_data
        )
        site = selectors.get_site(site_id=pk)
        return Response(SiteReadSerializer(site).data)


class SitePeopleView(TenantAPIView):
    """Who can be assigned work on this site: its own unit's active DMS people."""

    # Visits and complaints both assign people from here.
    required_permissions: ClassVar[list[str]] = []  # see required_any_permission
    required_any_permission: ClassVar[list[str]] = [
        "dms.service_appointment.view",
        "dms.ticket.view",
    ]

    def get(self, request: Request, org_slug: str, pk: str) -> Response:
        site = selectors.get_site(site_id=pk)
        people = dms_people_for_territory(
            organization=self.organization, territory_id=site.territory_id
        )
        return Response(UnitPersonSerializer(people, many=True).data)


class ScheduleListCreateView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.service_appointment.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": ["dms.service_appointment.create"],
    }

    def get(self, request: Request, org_slug: str) -> Response:
        # MANAGERS SEE EVERY VISIT, everybody else only their own.
        schedules = selectors.list_schedules(
            site_id=request.query_params.get("site_id"),
            technician_user_id=None if manages_visits(self) else request.user.id,
        )
        return Response(ScheduleReadSerializer(schedules, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = ScheduleCreateUpdateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        schedule = services.create_schedule(
            organization=self.organization,
            actor_user_id=request.user.id,
            **payload.validated_data,
        )
        return Response(ScheduleReadSerializer(schedule).data, status=status.HTTP_201_CREATED)


class ScheduleDetailView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.service_appointment.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.service_appointment.update"],
        "DELETE": ["dms.service_appointment.cancel"],
    }

    def patch(self, request: Request, org_slug: str, pk: str) -> Response:
        payload = ScheduleCreateUpdateSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = {k: v for k, v in payload.validated_data.items() if k != "site_id"}
        schedule = services.update_schedule(
            organization=self.organization,
            schedule_id=pk,
            actor_user_id=request.user.id,
            **data,
        )
        return Response(ScheduleReadSerializer(schedule).data)

    def delete(self, request: Request, org_slug: str, pk: str) -> Response:
        # `?confirm=true` says the user has seen what depends on this visit.
        services.delete_schedule(
            schedule_id=pk, confirmed=request.query_params.get("confirm") == "true"
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class VisitRescheduleView(TenantAPIView):
    """Put a cancelled visit back on the schedule, on a new date."""

    required_permissions: ClassVar[list[str]] = ["dms.service_appointment.update"]

    def post(self, request: Request, org_slug: str, pk: str) -> Response:
        payload = VisitRescheduleSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        schedule = services.reschedule_visit(
            organization=self.organization,
            schedule_id=pk,
            actor_user_id=request.user.id,
            **payload.validated_data,
        )
        return Response(ScheduleReadSerializer(schedule).data)


class VisitCancelView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.service_appointment.cancel"]

    def post(self, request: Request, org_slug: str, pk: str) -> Response:
        payload = VisitCancelSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        schedule = services.cancel_visit(
            schedule_id=pk, reason=payload.validated_data["reason"], actor_user_id=request.user.id
        )
        return Response(ScheduleReadSerializer(schedule).data)


class ScheduleDependenciesView(TenantAPIView):
    """What deleting a visit would affect, for the confirmation dialog."""

    required_permissions: ClassVar[list[str]] = ["dms.service_appointment.view"]

    def get(self, request: Request, org_slug: str, pk: str) -> Response:
        return Response(services.schedule_dependencies(schedule_id=pk))


class ServiceReportListCreateView(TenantAPIView):
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser, JSONParser]
    required_permissions: ClassVar[list[str]] = ["dms.service_report.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.service_report.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        site_id = request.query_params.get("site_id")
        reports = selectors.list_service_reports(site_id=site_id)
        return Response(ServiceReportReadSerializer(reports, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        data = request.data.dict() if hasattr(request.data, "dict") else request.data.copy()
        files = request.FILES.getlist("attachments")
        data.pop("attachments", None)
        report = services.create_service_report(
            files=files,
            **data
        )
        report_fetched = selectors.get_service_report(report_id=report.id)
        return Response(
            ServiceReportReadSerializer(report_fetched).data,
            status=status.HTTP_201_CREATED,
        )


class ServiceReportDetailView(TenantAPIView):
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser, JSONParser]
    required_permissions: ClassVar[list[str]] = ["dms.service_report.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.service_report.update"],
        "DELETE": ["dms.service_report.update"],  # no delete code of its own
    }

    def patch(self, request: Request, org_slug: str, pk: str) -> Response:
        data = request.data.dict() if hasattr(request.data, "dict") else request.data.copy()
        files = request.FILES.getlist("attachments")
        data.pop("attachments", None)
        data.pop("kept_attachment_ids", None)
        kept = _kept_attachment_ids(request)
        if kept is not None:
            data["kept_attachment_ids"] = kept
        report = services.update_service_report(
            report_id=pk,
            files=files,
            **data
        )
        report_fetched = selectors.get_service_report(report_id=report.id)
        return Response(ServiceReportReadSerializer(report_fetched).data)

    def delete(self, request: Request, org_slug: str, pk: str) -> Response:
        services.delete_service_report(report_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WaterReportListCreateView(TenantAPIView):
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser, JSONParser]
    required_permissions: ClassVar[list[str]] = ["dms.service_report.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.service_report.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        site_id = request.query_params.get("site_id")
        reports = selectors.list_water_reports(site_id=site_id)
        return Response(WaterReportReadSerializer(reports, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        data = request.data.dict() if hasattr(request.data, "dict") else request.data.copy()
        attachment = request.FILES.get("attachment")
        files = request.FILES.getlist("attachments")
        data.pop("attachment", None)
        data.pop("attachments", None)
        data.pop("zonePincode", None)
        data.pop("attachedItems", None)
        data.pop("attachmentName", None)
        site_id = data.pop("site_id", None)

        report = services.create_water_report(
            site_id=site_id,
            attachment=attachment,
            files=files,
            **data
        )
        return Response(WaterReportReadSerializer(report).data, status=status.HTTP_201_CREATED)


class WaterReportDetailView(TenantAPIView):
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser, JSONParser]
    required_permissions: ClassVar[list[str]] = ["dms.service_report.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.service_report.update"],
        "DELETE": ["dms.service_report.update"],  # no delete code of its own
    }

    def patch(self, request: Request, org_slug: str, pk: str) -> Response:
        data = request.data.dict() if hasattr(request.data, "dict") else request.data.copy()
        attachment = request.FILES.get("attachment")
        files = request.FILES.getlist("attachments")
        data.pop("attachment", None)
        data.pop("attachments", None)
        data.pop("zonePincode", None)
        data.pop("attachedItems", None)
        data.pop("attachmentName", None)
        data.pop("site_id", None)
        data.pop("kept_attachment_ids", None)
        kept = _kept_attachment_ids(request)
        if kept is not None:
            data["kept_attachment_ids"] = kept

        report = services.update_water_report(
            report_id=pk,
            attachment=attachment,
            files=files,
            **data
        )
        return Response(WaterReportReadSerializer(report).data)

    def delete(self, request: Request, org_slug: str, pk: str) -> Response:
        services.delete_water_report(report_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


def _complaint_payload(request: Request) -> dict:
    """The writable fields of a complaint form, by name -- nothing else gets through."""
    data = request.data
    out: dict = {}
    for key in ("description", "priority"):
        if key in data:
            out[key] = data.get(key)
    if "assigned_user_id" in data:
        out["assigned_user_id"] = data.get("assigned_user_id") or None
    return out


class ComplaintListCreateView(TenantAPIView):
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser, JSONParser]
    required_permissions: ClassVar[list[str]] = ["dms.ticket.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.ticket.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        complaints = selectors.list_complaints(
            site_id=request.query_params.get("site_id"),
            only_for_user_id=None if manages_complaints(self) else request.user.id,
        )
        return Response(ComplaintReadSerializer(complaints, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = _complaint_payload(request)
        complaint = services.create_complaint(
            organization=self.organization,
            site_id=request.data.get("site_id"),
            actor_user_id=request.user.id,
            can_manage=manages_complaints(self),
            attachment=request.FILES.get("attachment"),
            files=request.FILES.getlist("attachments"),
            **payload,
        )
        return Response(ComplaintReadSerializer(complaint).data, status=status.HTTP_201_CREATED)


class ComplaintDetailView(TenantAPIView):
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser, JSONParser]
    required_permissions: ClassVar[list[str]] = ["dms.ticket.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.ticket.update"],
        "DELETE": ["dms.ticket.close"],
    }

    def patch(self, request: Request, org_slug: str, pk: str) -> Response:
        complaint = services.update_complaint(
            organization=self.organization,
            complaint_id=pk,
            actor_user_id=request.user.id,
            can_manage=manages_complaints(self),
            attachment=request.FILES.get("attachment"),
            files=request.FILES.getlist("attachments"),
            kept_attachment_ids=_kept_attachment_ids(request),
            clear_attachment=request.data.get("clear_attachment") == "true",
            **_complaint_payload(request),
        )
        return Response(ComplaintReadSerializer(complaint).data)

    def delete(self, request: Request, org_slug: str, pk: str) -> Response:
        services.delete_complaint(complaint_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)

def _report_for_sign_link(token: str) -> ServiceReport | None:
    """
    The report a public sign link names, WHICHEVER DEALERSHIP FILED IT.

    `all_territories`, deliberately. Nobody is signed in on these two endpoints --
    the customer signing has no membership and no grant -- so there is no
    dealership scope to apply, and `TenantAPIView` never runs to decide one.
    THE TOKEN IS THE CREDENTIAL: it names one report, and that is the reach.
    Before `NOT_SET` this read `objects` and got "every dealership" by
    accident; now it says so on purpose.
    """
    return ServiceReport.all_territories.filter(sign_link_token=token).first()


class ComplaintStatusView(TenantAPIView):
    """Start work, resolve (with what was done), close, or reopen a complaint."""

    required_permissions: ClassVar[list[str]] = ["dms.ticket.view"]

    def post(self, request: Request, org_slug: str, pk: str) -> Response:
        payload = ComplaintStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        complaint = services.set_complaint_status(
            complaint_id=pk,
            status=payload.validated_data["status"],
            notes=payload.validated_data.get("notes", ""),
            actor_user_id=request.user.id,
            can_manage=manages_complaints(self),
        )
        return Response(ComplaintReadSerializer(complaint).data)


class PublicServiceReportView(APIView):
    authentication_classes: ClassVar[list] = []
    permission_classes: ClassVar[list] = []

    def get(self, request: Request, org_slug: str, token: str) -> Response:
        report = _report_for_sign_link(token)
        if not report:
            from .exceptions import not_found
            raise not_found("Report")

        if report.client_signature:
            return Response(
                {
                    "detail": "This report has already been signed and is locked.",
                    "already_signed": True,
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # The serializer reads `report.attachments`, a reverse relation through
        # the dealership-scoped manager -- confined to THIS report's dealership,
        # the narrowest scope that shows the page. Nobody is signed in, so no
        # reporting chart applies (C72 piece 4): the token is the credential and
        # the whole report is the holder's to read.
        with territory_scope(frozenset({report.territory_id})), people_scope(None):
            data = ServiceReportReadSerializer(report, context={"request": request}).data
        return Response(data)

class PublicServiceReportSignView(APIView):
    authentication_classes: ClassVar[list] = []
    permission_classes: ClassVar[list] = []

    def post(self, request: Request, org_slug: str, token: str) -> Response:
        report = _report_for_sign_link(token)
        if not report:
            from .exceptions import not_found
            raise not_found("Report")

        if report.client_signature:
            return Response(
                {"detail": "This report has already been signed."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        signature = request.data.get("signature")
        client_name = request.data.get("client_name")
        if not signature or not client_name:
            return Response(
                {"detail": "Signature and name are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        import base64
        import uuid

        from django.core.files.base import ContentFile

        try:
            format, imgstr = signature.split(';base64,')
            ext = format.split('/')[-1]
            data = ContentFile(base64.b64decode(imgstr), name=f"{uuid.uuid4().hex}.{ext}")
        except Exception:
            return Response(
                {"detail": "Invalid signature format."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Through the service, so signing here completes the visit too.
        services.record_client_signature(
            report=report, signature_file=data, client_name=client_name
        )

        return Response({"detail": "Signature saved successfully"})


# ============================================================================
# Assets (Services -> Assets, 2026-12-01)
# ============================================================================


class AssetListView(TenantAPIView):
    """
    Services -> Assets. GET: the list (`search`, `status`, `item_id`,
    `customer_id`, `contact_id`). POST: New Asset, filed where the person files.
    """

    required_permissions: ClassVar[list[str]] = ["dms.asset.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.asset.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        params = request.query_params
        assets = selectors.list_assets(
            search=params.get("search", "").strip(),
            status=params.get("status", ""),
            item_id=params.get("item_id") or None,
            customer_id=params.get("customer_id") or None,
            contact_id=params.get("contact_id") or None,
        )
        return Response(AssetRecordSerializer(assets, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = AssetWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        asset = services.create_asset(
            territory_id=self.home_for(Asset),
            actor_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=self.home_for(Asset),
            ),
        )
        record = selectors.get_asset(asset_id=asset.id)
        return Response(AssetRecordSerializer(record).data, status=status.HTTP_201_CREATED)


class AssetDetailView(TenantAPIView):
    """One asset: GET, PATCH (only the fields sent change), DELETE."""

    required_permissions: ClassVar[list[str]] = ["dms.asset.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.asset.update"],
        "DELETE": ["dms.asset.delete"],
    }

    def _record(self, pk):
        record = selectors.get_asset(asset_id=pk)
        if not record:
            raise NotFound("Asset not found.")
        return record

    def get(self, request: Request, org_slug: str, pk) -> Response:
        return Response(AssetRecordSerializer(self._record(pk)).data)

    def patch(self, request: Request, org_slug: str, pk) -> Response:
        self._record(pk)
        payload = AssetWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        services.update_asset(
            asset_id=pk,
            actor_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=territory_of(Asset, pk),
            ),
        )
        return Response(AssetRecordSerializer(self._record(pk)).data)

    def delete(self, request: Request, org_slug: str, pk) -> Response:
        self._record(pk)
        services.delete_asset(asset_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AssetChoicesView(TenantAPIView):
    """
    The asset form's pickers: `kind` = item | customer | contact, `search`.
    On `dms.asset.view` -- whoever may add or edit an asset holds it (C79 rule
    5) and may not hold `dms.item.view` / `dms.customer.view`.
    """

    required_permissions: ClassVar[list[str]] = ["dms.asset.view"]

    PICKERS: ClassVar[dict] = {
        "item": (selectors.asset_item_choices, AssetItemChoiceSerializer),
        "customer": (selectors.asset_customer_choices, AssetCustomerChoiceSerializer),
        "contact": (selectors.asset_contact_choices, AssetContactChoiceSerializer),
    }

    def get(self, request: Request, org_slug: str, kind: str) -> Response:
        if kind not in self.PICKERS:
            raise NotFound("No such picker.")
        choose, serializer = self.PICKERS[kind]
        narrowed = (
            {"customer_id": request.query_params.get("customer_id") or None}
            if choose is selectors.request_asset_choices
            else {}
        )
        if kind == "item":
            # R3: `?territory=<id>` -- only items that fit a record filed there.
            narrowed["fits"] = picker_fit(self.organization, request)
        rows = choose(search=request.query_params.get("search", "").strip(), **narrowed)
        return Response(serializer(rows, many=True).data)


# ============================================================================
# Requests (Services -> Requests, 2026-12-01)
# ============================================================================


class RequestListView(TenantAPIView):
    """
    Services -> Requests. GET: the list (`search`, `status`, `customer_id`,
    `contact_id`, `asset_id`). POST: New Request, filed where the person files.
    """

    required_permissions: ClassVar[list[str]] = ["dms.request.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.request.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        params = request.query_params
        rows = selectors.list_requests(
            search=params.get("search", "").strip(),
            status=params.get("status", ""),
            customer_id=params.get("customer_id") or None,
            contact_id=params.get("contact_id") or None,
            asset_id=params.get("asset_id") or None,
        )
        return Response(RequestRecordSerializer(rows, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = RequestWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        made = services.create_request(
            territory_id=self.home_for(ServiceRequest),
            actor_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=self.home_for(ServiceRequest),
            ),
        )
        record = selectors.get_request(request_id=made.id)
        return Response(RequestRecordSerializer(record).data, status=status.HTTP_201_CREATED)


class RequestDetailView(TenantAPIView):
    """One request: GET, PATCH (only what is sent; open requests only), DELETE (New only)."""

    required_permissions: ClassVar[list[str]] = ["dms.request.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.request.update"],
        "DELETE": ["dms.request.delete"],
    }

    def _record(self, pk):
        record = selectors.get_request(request_id=pk)
        if not record:
            raise NotFound("Request not found.")
        return record

    def get(self, request: Request, org_slug: str, pk) -> Response:
        return Response(RequestRecordSerializer(self._record(pk)).data)

    def patch(self, request: Request, org_slug: str, pk) -> Response:
        self._record(pk)
        payload = RequestWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        services.update_request(
            request_id=pk,
            actor_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=territory_of(ServiceRequest, pk),
            )
        )
        return Response(RequestRecordSerializer(self._record(pk)).data)

    def delete(self, request: Request, org_slug: str, pk) -> Response:
        self._record(pk)
        services.delete_request(request_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RequestStatusView(TenantAPIView):
    """
    POST {status, reason}: move a request along. Cancelling needs
    `dms.request.cancel`; every other move (In Progress, Completed, taking it
    back) `dms.request.update` -- which one depends on what is sent, so it is
    checked here (`require_permissions`), beside the page's `view`.
    """

    required_permissions: ClassVar[list[str]] = ["dms.request.view"]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        if not selectors.get_request(request_id=pk):
            raise NotFound("Request not found.")
        payload = RequestStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        wanted = payload.validated_data["status"]
        self.require_permissions(
            "dms.request.cancel" if wanted == RequestStatus.CANCELLED else "dms.request.update"
        )
        services.set_request_status(
            request_id=pk,
            actor_user_id=request.user.id,
            status=wanted,
            reason=payload.validated_data["reason"],
        )
        return Response(RequestRecordSerializer(selectors.get_request(request_id=pk)).data)


class RequestChoicesView(TenantAPIView):
    """
    The request form's pickers: `kind` = asset | customer | contact, `search`.
    On `dms.request.view`: whoever raises requests may not hold
    `dms.asset.view` or `dms.customer.view`. An asset brings its customer and
    address, so picking one fills the rest (the owner, 2026-12-01).
    """

    required_permissions: ClassVar[list[str]] = ["dms.request.view"]

    PICKERS: ClassVar[dict] = {
        "asset": (selectors.request_asset_choices, RequestAssetChoiceSerializer),
        "customer": (selectors.asset_customer_choices, AssetCustomerChoiceSerializer),
        "contact": (selectors.asset_contact_choices, AssetContactChoiceSerializer),
    }

    def get(self, request: Request, org_slug: str, kind: str) -> Response:
        if kind not in self.PICKERS:
            raise NotFound("No such picker.")
        choose, serializer = self.PICKERS[kind]
        narrowed = (
            {"customer_id": request.query_params.get("customer_id") or None}
            if choose is selectors.request_asset_choices
            else {}
        )
        if kind == "item":
            # R3: `?territory=<id>` -- only items that fit a record filed there.
            narrowed["fits"] = picker_fit(self.organization, request)
        rows = choose(search=request.query_params.get("search", "").strip(), **narrowed)
        return Response(serializer(rows, many=True).data)


# ---------------------------------------------------------------------------
# Work orders (Services -> Work Orders, 2026-12-02)
# ---------------------------------------------------------------------------


class WorkOrderListView(TenantAPIView):
    """
    Services -> Work Orders. GET: the list (`search`, `status`, `customer_id`,
    `asset_id`, `request_id`). POST: a work order made DIRECTLY (no request),
    filed where the person files.
    """

    required_permissions: ClassVar[list[str]] = ["dms.work_order.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.work_order.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        params = request.query_params
        rows = selectors.list_work_orders(
            search=params.get("search", "").strip(),
            status=params.get("status", ""),
            customer_id=params.get("customer_id") or None,
            asset_id=params.get("asset_id") or None,
            request_id=params.get("request_id") or None,
        )
        return Response(WorkOrderRecordSerializer(rows, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = WorkOrderWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        made = services.create_work_order(
            territory_id=self.home_for(WorkOrder),
            actor_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=self.home_for(WorkOrder),
            ),
        )
        record = selectors.get_work_order(work_order_id=made.id)
        return Response(WorkOrderRecordSerializer(record).data, status=status.HTTP_201_CREATED)


class WorkOrderDetailView(TenantAPIView):
    """One work order: GET, PATCH (only what is sent; open ones only), DELETE (New only)."""

    required_permissions: ClassVar[list[str]] = ["dms.work_order.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.work_order.update"],
        "DELETE": ["dms.work_order.delete"],
    }

    def _record(self, pk):
        record = selectors.get_work_order(work_order_id=pk)
        if not record:
            raise NotFound("Work order not found.")
        return record

    def get(self, request: Request, org_slug: str, pk) -> Response:
        return Response(WorkOrderRecordSerializer(self._record(pk)).data)

    def patch(self, request: Request, org_slug: str, pk) -> Response:
        self._record(pk)
        payload = WorkOrderWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        services.update_work_order(
            work_order_id=pk,
            actor_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=territory_of(WorkOrder, pk),
            )
        )
        return Response(WorkOrderRecordSerializer(self._record(pk)).data)

    def delete(self, request: Request, org_slug: str, pk) -> Response:
        self._record(pk)
        services.delete_work_order(work_order_id=pk, actor_user_id=request.user.id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkOrderStatusView(TenantAPIView):
    """
    POST {status, reason}: move a work order along (by hand until appointments
    exist). Cancelling needs `dms.work_order.cancel`; every other move
    `dms.work_order.update` -- which one depends on what is sent, so it is
    checked here, beside the page's `view`. Its request follows.
    """

    required_permissions: ClassVar[list[str]] = ["dms.work_order.view"]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        if not selectors.get_work_order(work_order_id=pk):
            raise NotFound("Work order not found.")
        payload = WorkOrderStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        wanted = payload.validated_data["status"]
        self.require_permissions(
            "dms.work_order.cancel"
            if wanted == WorkOrderStatus.CANCELLED
            else "dms.work_order.update"
        )
        services.set_work_order_status(
            work_order_id=pk,
            actor_user_id=request.user.id,
            status=wanted,
            reason=payload.validated_data["reason"],
        )
        return Response(
            WorkOrderRecordSerializer(selectors.get_work_order(work_order_id=pk)).data
        )


class RequestConvertView(TenantAPIView):
    """
    POST: CONVERT a request TO A WORK ORDER (2026-12-02). Seeing the request
    (`dms.request.view`) and creating work orders (`dms.work_order.create`).
    The body is New Work Order's form, filled in from the request (2026-12-04):
    every key optional, one not sent keeps the request's value; the customer is
    the request's. Answers with the new work order, which the screen opens.
    """

    required_permissions: ClassVar[list[str]] = ["dms.request.view", "dms.work_order.create"]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        if not selectors.get_request(request_id=pk):
            raise NotFound("Request not found.")
        payload = WorkOrderWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        made = services.convert_request_to_work_order(
            request_id=pk,
            actor_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=territory_of(ServiceRequest, pk),
            )
        )
        record = selectors.get_work_order(work_order_id=made.id)
        return Response(WorkOrderRecordSerializer(record).data, status=status.HTTP_201_CREATED)


class WorkOrderChoicesView(TenantAPIView):
    """
    The work order form's pickers: `kind` = asset | customer | contact | item,
    `search`. On `dms.work_order.view`: whoever makes work orders may not hold
    the asset, customer or request permissions.
    """

    required_permissions: ClassVar[list[str]] = ["dms.work_order.view"]

    PICKERS: ClassVar[dict] = {
        "asset": (selectors.request_asset_choices, RequestAssetChoiceSerializer),
        "customer": (selectors.asset_customer_choices, AssetCustomerChoiceSerializer),
        "contact": (selectors.asset_contact_choices, AssetContactChoiceSerializer),
        "item": (selectors.work_order_item_choices, ProductPresetReadSerializer),
    }

    def get(self, request: Request, org_slug: str, kind: str) -> Response:
        if kind not in self.PICKERS:
            raise NotFound("No such picker.")
        choose, serializer = self.PICKERS[kind]
        narrowed = (
            {"customer_id": request.query_params.get("customer_id") or None}
            if choose is selectors.request_asset_choices
            else {}
        )
        if kind == "item":
            # R3: `?territory=<id>` -- only items that fit a record filed there.
            narrowed["fits"] = picker_fit(self.organization, request)
        rows = choose(search=request.query_params.get("search", "").strip(), **narrowed)
        return Response(serializer(rows, many=True).data)


# ---------------------------------------------------------------------------
# AMC plans (Services -> AMC Plans, 2026-12-04)
# ---------------------------------------------------------------------------


def _plan_out(request: Request, record):
    """A plan record; the request makes its type's document addresses whole."""
    return AmcPlanRecordSerializer(record, context={"request": request}).data


def _type_out(request: Request, record, many: bool = False):
    return AmcTypeRecordSerializer(record, many=many, context={"request": request}).data


class AmcPlanListView(TenantAPIView):
    """
    Services -> AMC Plans. GET: the list (`search`, `customer_id`, `asset_id`).
    POST: a new plan, filed where the person files (`home_for`).
    """

    required_permissions: ClassVar[list[str]] = ["dms.amc_plan.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.amc_plan.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        params = request.query_params
        rows = selectors.list_amc_plans(
            search=params.get("search", "").strip(),
            customer_id=params.get("customer_id") or None,
            asset_id=params.get("asset_id") or None,
        )
        return Response(
            AmcPlanRecordSerializer(rows, many=True, context={"request": request}).data
        )

    def post(self, request: Request, org_slug: str) -> Response:
        payload = AmcPlanWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        made = services.create_amc_plan(
            territory_id=self.home_for(AmcPlan),
            actor_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=self.home_for(AmcPlan),
            ),
        )
        record = selectors.get_amc_plan(plan_id=made.id)
        return Response(_plan_out(request, record), status=status.HTTP_201_CREATED)


class AmcPlanDetailView(TenantAPIView):
    """One plan: GET, PATCH (only what is sent; live ones only), DELETE (no visit done)."""

    required_permissions: ClassVar[list[str]] = ["dms.amc_plan.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.amc_plan.update"],
        "DELETE": ["dms.amc_plan.delete"],
    }

    def _record(self, pk):
        record = selectors.get_amc_plan(plan_id=pk)
        if not record:
            raise NotFound("AMC plan not found.")
        return record

    def get(self, request: Request, org_slug: str, pk) -> Response:
        return Response(_plan_out(request, self._record(pk)))

    def patch(self, request: Request, org_slug: str, pk) -> Response:
        self._record(pk)
        payload = AmcPlanWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        services.update_amc_plan(
            plan_id=pk,
            actor_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=territory_of(AmcPlan, pk),
            )
        )
        return Response(_plan_out(request, self._record(pk)))

    def delete(self, request: Request, org_slug: str, pk) -> Response:
        self._record(pk)
        services.delete_amc_plan(plan_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AmcPlanStatusView(TenantAPIView):
    """
    POST {status, reason}: CANCELLED cancels (`dms.amc_plan.cancel`, a reason
    required); ACTIVE takes a cancelled plan back (`dms.amc_plan.update`) --
    which one depends on what is sent, so it is checked here, beside the
    page's `view`.
    """

    required_permissions: ClassVar[list[str]] = ["dms.amc_plan.view"]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        if not selectors.get_amc_plan(plan_id=pk):
            raise NotFound("AMC plan not found.")
        payload = AmcPlanStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        wanted = payload.validated_data["status"]
        if wanted == AmcPlanStatus.CANCELLED:
            self.require_permissions("dms.amc_plan.cancel")
            services.cancel_amc_plan(
                plan_id=pk, actor_user_id=request.user.id, reason=payload.validated_data["reason"]
            )
        else:
            self.require_permissions("dms.amc_plan.update")
            services.restore_amc_plan(plan_id=pk, actor_user_id=request.user.id)
        return Response(_plan_out(request, selectors.get_amc_plan(plan_id=pk)))


class AmcPlanChoicesView(TenantAPIView):
    """
    The AMC plan form's pickers, on `dms.amc_plan.view` (whoever makes plans may
    not hold the asset or customer permissions): `customer`; `asset` -- the
    picked customer's active assets (`customer_id`); `type` -- the ACTIVE AMC
    types with their clauses, which a new plan copies (2026-12-07). `search`
    narrows the first two.
    """

    required_permissions: ClassVar[list[str]] = ["dms.amc_plan.view"]

    PICKERS: ClassVar[dict] = {
        "customer": (selectors.asset_customer_choices, AssetCustomerChoiceSerializer),
        "asset": (selectors.request_asset_choices, RequestAssetChoiceSerializer),
    }

    def get(self, request: Request, org_slug: str, kind: str) -> Response:
        if kind == "type":
            return Response(_type_out(request, self._types_for_plan(request), many=True))
        if kind not in self.PICKERS:
            raise NotFound("No such picker.")
        choose, serializer = self.PICKERS[kind]
        narrowed = (
            {"customer_id": request.query_params.get("customer_id") or None}
            if kind == "asset"
            else {}
        )
        rows = choose(search=request.query_params.get("search", "").strip(), **narrowed)
        return Response(serializer(rows, many=True).data)

    def _types_for_plan(self, request: Request):
        """
        ACTIVE types filed at the plan's territory or above it (2026-12-08):
        an existing plan's (`plan_id`, Edit), else where a new plan from this
        person is filed (`home_for`). Nowhere to file: none.
        """
        plan_id = request.query_params.get("plan_id")
        if plan_id:
            plan = selectors.get_amc_plan(plan_id=plan_id)
            if not plan:
                raise NotFound("AMC plan not found.")
            return selectors.amc_type_choices(territory_id=plan.territory_id)
        try:
            home = self.home_for(AmcPlan)
        except ConflictError:
            home = None
        return selectors.amc_type_choices(territory_id=home)


# ---------------------------------------------------------------------------
# AMC types (DMS settings -> Masters -> AMC Types, 2026-12-07)
#
# FILED AT A TERRITORY (2026-12-08): a person sees the types of their area and
# of every box above their places, and changes only those in their area.
# ---------------------------------------------------------------------------


class _AmcTypeView(TenantAPIView):
    def seen(self) -> frozenset | None:
        return resolve_territories_with_ancestors(self.membership, self.app_code)

    def record(self, pk):
        record = selectors.get_amc_type(type_id=pk, territories=self.seen())
        if not record:
            raise NotFound("AMC type not found.")
        return record

    def new_type_home(self, wanted):
        """
        Where a NEW type is filed: the territory the form chose, if it is a
        place this person may file a type at -- anything else is a 404, as a
        territory they cannot see must be. Nothing chosen: their own place
        (the root for the owner).
        """
        home = home_for(
            AmcPlanType,
            membership=self.membership,
            organization=self.organization,
            requested=str(wanted) if wanted else None,
            app=self.app_code,
        )
        if wanted and home != wanted:
            raise NotFound("Territory not found.")
        return home


class AmcTypeListView(_AmcTypeView):
    """
    Masters -> AMC Types. GET: the types this person sees, active or not.
    POST: a new one, at the territory chosen (`territory_id`) or their own.
    """

    required_permissions: ClassVar[list[str]] = ["dms.amc_type.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.amc_type.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        rows = selectors.list_amc_types(territories=self.seen())
        return Response(_type_out(request, rows, many=True))

    def post(self, request: Request, org_slug: str) -> Response:
        payload = AmcTypeWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        territory_id = self.new_type_home(data.pop("territory_id", None))
        made = services.create_amc_type(
            territory_id=territory_id, actor_user_id=request.user.id, **data
        )
        record = self.record(made.id)
        return Response(
            _type_out(request, record),
            status=status.HTTP_201_CREATED,
        )


class AmcTypeDetailView(_AmcTypeView):
    """
    One type: GET; PATCH (name, description, covers parts, active, clauses --
    what is sent); DELETE (refused while a plan is on it).
    """

    required_permissions: ClassVar[list[str]] = ["dms.amc_type.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.amc_type.update"],
        "DELETE": ["dms.amc_type.delete"],
    }

    def get(self, request: Request, org_slug: str, pk) -> Response:
        return Response(_type_out(request, self.record(pk)))

    def patch(self, request: Request, org_slug: str, pk) -> Response:
        self.record(pk)
        payload = AmcTypeWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("territory_id", None)  # a type never moves
        services.update_amc_type(type_id=pk, actor_user_id=request.user.id, **data)
        return Response(_type_out(request, self.record(pk)))

    def delete(self, request: Request, org_slug: str, pk) -> Response:
        self.record(pk)
        services.delete_amc_type(type_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AmcTypeDocumentListView(_AmcTypeView):
    """
    POST (multipart: `file`, optional `title`): add a document to a type --
    changing the type, so `dms.amc_type.update` beside the page's `view` (C81).
    """

    required_permissions: ClassVar[list[str]] = ["dms.amc_type.view", "dms.amc_type.update"]
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        self.record(pk)
        payload = AmcTypeDocumentWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.add_amc_type_document(
            type_id=pk, actor_user_id=request.user.id, **payload.validated_data
        )
        record = self.record(pk)
        return Response(
            _type_out(request, record),
            status=status.HTTP_201_CREATED,
        )


class AmcTypeDocumentDetailView(_AmcTypeView):
    """DELETE: take a document (and its file) off a type -- `update`, beside `view`."""

    required_permissions: ClassVar[list[str]] = ["dms.amc_type.view", "dms.amc_type.update"]

    def delete(self, request: Request, org_slug: str, pk, document_id) -> Response:
        self.record(pk)
        services.delete_amc_type_document(type_id=pk, document_id=document_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AmcTypeTerritoryChoicesView(TenantAPIView):
    """
    New AMC Type's Territory field (2026-12-08): the open places this person
    may file a type at, in tree order -- `{id, name, kind, depth}`, the root
    named after the organisation. On `dms.amc_type.create`: only who may make
    a type needs it.
    """

    required_permissions: ClassVar[list[str]] = ["dms.amc_type.create"]

    def get(self, request: Request, org_slug: str) -> Response:
        places = selectors.amc_type_homes(
            organization=self.organization,
            app=self.app_code,
            allowed=allowed_territories.get(),
        )
        return Response(
            [
                {
                    "id": str(place.id),
                    "name": place.display_name,
                    "kind": place.kind,
                    "depth": place.depth,
                }
                for place in places
            ]
        )


# ---------------------------------------------------------------------------
# Scheduled Maintenance (Services -> Scheduled Maintenance, 2026-12-07)
# ---------------------------------------------------------------------------


class MaintenanceScheduleListView(TenantAPIView):
    """
    Services -> Scheduled Maintenance. GET: the list (`search`, `status`,
    `customer_id`, `plan_id`, `asset_id` -- the plan's and the asset's panels
    ask for theirs). POST: a new schedule. It LIVES WHERE ITS PLAN LIVES (the
    owner, 2026-12-07), so the service files it, not `home_for`.
    """

    required_permissions: ClassVar[list[str]] = ["dms.maintenance_schedule.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": ["dms.maintenance_schedule.create"]
    }

    def get(self, request: Request, org_slug: str) -> Response:
        params = request.query_params
        rows = selectors.list_maintenance_schedules(
            search=params.get("search", "").strip(),
            status=params.get("status", ""),
            customer_id=params.get("customer_id") or None,
            plan_id=params.get("plan_id") or None,
            asset_id=params.get("asset_id") or None,
        )
        return Response(MaintenanceScheduleRecordSerializer(rows, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = MaintenanceScheduleWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        made = services.create_maintenance_schedule(
            organization=self.organization, actor_user_id=request.user.id, **payload.validated_data
        )
        record = selectors.get_maintenance_schedule(schedule_id=made.id)
        return Response(
            MaintenanceScheduleRecordSerializer(record).data, status=status.HTTP_201_CREATED
        )


class MaintenanceScheduleDetailView(TenantAPIView):
    """One schedule: GET, PATCH (what is sent; Active ones only), DELETE (no work order made)."""

    required_permissions: ClassVar[list[str]] = ["dms.maintenance_schedule.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.maintenance_schedule.update"],
        "DELETE": ["dms.maintenance_schedule.delete"],
    }

    def _record(self, pk):
        record = selectors.get_maintenance_schedule(schedule_id=pk)
        if not record:
            raise NotFound("Scheduled maintenance not found.")
        return record

    def get(self, request: Request, org_slug: str, pk) -> Response:
        return Response(MaintenanceScheduleRecordSerializer(self._record(pk)).data)

    def patch(self, request: Request, org_slug: str, pk) -> Response:
        self._record(pk)
        payload = MaintenanceScheduleWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        services.update_maintenance_schedule(
            organization=self.organization,
            schedule_id=pk,
            actor_user_id=request.user.id,
            **payload.validated_data,
        )
        return Response(MaintenanceScheduleRecordSerializer(self._record(pk)).data)

    def delete(self, request: Request, org_slug: str, pk) -> Response:
        self._record(pk)
        services.delete_maintenance_schedule(schedule_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MaintenanceScheduleStatusView(TenantAPIView):
    """
    POST {status, reason}: CANCELLED cancels (`dms.maintenance_schedule.cancel`,
    a reason required); ACTIVE takes a cancelled schedule back
    (`dms.maintenance_schedule.update`) -- which one depends on what is sent,
    so it is checked here, beside the page's `view`.
    """

    required_permissions: ClassVar[list[str]] = ["dms.maintenance_schedule.view"]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        if not selectors.get_maintenance_schedule(schedule_id=pk):
            raise NotFound("Scheduled maintenance not found.")
        payload = MaintenanceScheduleStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        if payload.validated_data["status"] == MaintenanceScheduleStatus.CANCELLED:
            self.require_permissions("dms.maintenance_schedule.cancel")
            services.cancel_maintenance_schedule(
                schedule_id=pk,
                actor_user_id=request.user.id,
                reason=payload.validated_data["reason"],
            )
        else:
            self.require_permissions("dms.maintenance_schedule.update")
            services.restore_maintenance_schedule(schedule_id=pk, actor_user_id=request.user.id)
        record = selectors.get_maintenance_schedule(schedule_id=pk)
        return Response(MaintenanceScheduleRecordSerializer(record).data)


class MaintenanceVisitActionView(TenantAPIView):
    """
    POST {date, action, on_date?, reason?} -- a MISSED visit (the owner,
    2026-12-08): `make` makes its work order and unassigned appointment late,
    dated `on_date`, in the owner's name; `skip` records that it
    will not happen, with a reason; `undo_skip` makes a skipped one missed
    again. All three change the schedule: `dms.maintenance_schedule.update`
    beside the page's `view` (C81). Answers with the schedule.
    """

    required_permissions: ClassVar[list[str]] = [
        "dms.maintenance_schedule.view",
        "dms.maintenance_schedule.update",
    ]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        if not selectors.get_maintenance_schedule(schedule_id=pk):
            raise NotFound("Scheduled maintenance not found.")
        payload = MaintenanceVisitActionSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        if data["action"] == "make":
            services.make_missed_visit(
                organization=self.organization,
                schedule_id=pk,
                visit_date=data["date"],
                on_date=data.get("on_date"),
                actor_user_id=request.user.id,
            )
        elif data["action"] == "skip":
            services.skip_missed_visit(
                schedule_id=pk,
                visit_date=data["date"],
                reason=data["reason"],
                actor_user_id=request.user.id,
            )
        else:
            services.undo_skipped_visit(
                schedule_id=pk, visit_date=data["date"], actor_user_id=request.user.id
            )
        record = selectors.get_maintenance_schedule(schedule_id=pk)
        return Response(MaintenanceScheduleRecordSerializer(record).data)


class MaintenanceScheduleChoicesView(TenantAPIView):
    """
    The schedule form's pickers, on `dms.maintenance_schedule.view` (whoever
    makes schedules may not hold the plan, asset or item permissions), in the
    form's order: `customer`; `plan` -- that customer's LIVE plans
    (`customer_id`); `asset` -- the picked plan's assets (`plan_id`); `item`
    -- the template's lines. `search` narrows each. `owner` (2026-12-08)
    -- who may be the owner for the picked plan (`plan_id`): the
    people placed at its territory or above it, and the owner.
    """

    required_permissions: ClassVar[list[str]] = ["dms.maintenance_schedule.view"]

    PICKERS: ClassVar[dict] = {
        "customer": (selectors.asset_customer_choices, AssetCustomerChoiceSerializer, None),
        "plan": (
            selectors.maintenance_plan_choices, MaintenancePlanChoiceSerializer, "customer_id"
        ),
        "asset": (selectors.maintenance_asset_choices, RequestAssetChoiceSerializer, "plan_id"),
        "item": (selectors.work_order_item_choices, ProductPresetReadSerializer, None),
    }

    def get(self, request: Request, org_slug: str, kind: str) -> Response:
        if kind == "owner":
            try:
                plan_id = uuid.UUID(request.query_params.get("plan_id") or "")
            except ValueError:
                return Response([])
            plan = AmcPlan.objects.filter(id=plan_id).first()
            if plan is None:
                return Response([])
            people = dms_people_seeing_territory(
                organization=self.organization, territory_id=plan.territory_id
            )
            return Response(
                [{"user_id": str(p.user_id), "name": p.name, "email": p.email} for p in people]
            )
        if kind not in self.PICKERS:
            raise NotFound("No such picker.")
        choose, serializer, narrowed_by = self.PICKERS[kind]
        narrowed = (
            {narrowed_by: request.query_params.get(narrowed_by) or None} if narrowed_by else {}
        )
        if kind == "item":
            narrowed["fits"] = picker_fit(self.organization, request)
        rows = choose(search=request.query_params.get("search", "").strip(), **narrowed)
        return Response(serializer(rows, many=True).data)


# ---------------------------------------------------------------------------
# Service appointments (Services -> Service Appointments, 2026-12-03)
# ---------------------------------------------------------------------------


class AppointmentListView(TenantAPIView):
    """
    Services -> Service Appointments. GET: the list (`when` = today |
    upcoming | overdue, `status`, `work_order_id`, `technician_user_id`,
    `search`). POST: a new appointment for an open work order -- filed at its
    technician's place, so the service decides where it lives, not `home_for`.
    """

    required_permissions: ClassVar[list[str]] = ["dms.service_appointment.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": ["dms.service_appointment.create"]
    }

    def get(self, request: Request, org_slug: str) -> Response:
        params = request.query_params
        rows = selectors.list_appointments(
            search=params.get("search", "").strip(),
            status=params.get("status", ""),
            when=params.get("when", ""),
            work_order_id=params.get("work_order_id") or None,
            technician_user_id=params.get("technician_user_id") or None,
        )
        return Response(AppointmentRecordSerializer(rows, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = AppointmentCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        made = services.create_appointment(
            organization=self.organization,
            actor_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=territory_of(WorkOrder, payload.validated_data.get("work_order_id")),
            ),
        )
        record = selectors.get_appointment(appointment_id=made.id) or made
        return Response(
            AppointmentRecordSerializer(record).data, status=status.HTTP_201_CREATED
        )


class AppointmentDetailView(TenantAPIView):
    """One appointment: GET, PATCH (only what is sent; open ones only), DELETE (Scheduled only)."""

    required_permissions: ClassVar[list[str]] = ["dms.service_appointment.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.service_appointment.update"],
        "DELETE": ["dms.service_appointment.delete"],
    }

    def _record(self, pk):
        record = selectors.get_appointment(appointment_id=pk)
        if not record:
            raise NotFound("Appointment not found.")
        return record

    def get(self, request: Request, org_slug: str, pk) -> Response:
        return Response(AppointmentRecordSerializer(self._record(pk)).data)

    def patch(self, request: Request, org_slug: str, pk) -> Response:
        self._record(pk)
        payload = AppointmentWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        changed = services.update_appointment(
            organization=self.organization,
            appointment_id=pk,
            actor_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=territory_of(ServiceAppointment, pk),
            ),
        )
        # A new technician may move it out of this person's sight; they still
        # see what they just saved.
        record = selectors.get_appointment(appointment_id=pk) or changed
        return Response(AppointmentRecordSerializer(record).data)

    def delete(self, request: Request, org_slug: str, pk) -> Response:
        self._record(pk)
        services.delete_appointment(appointment_id=pk, actor_user_id=request.user.id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AppointmentStatusView(TenantAPIView):
    """
    POST {status, reason}: start, complete, cancel or take back an appointment.
    Cancelling needs `dms.service_appointment.cancel`; every other move
    `dms.service_appointment.update` -- which one depends on what is sent, so it
    is checked here, beside the page's `view`. Starting one moves a New work
    order to In Progress.
    """

    required_permissions: ClassVar[list[str]] = ["dms.service_appointment.view"]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        if not selectors.get_appointment(appointment_id=pk):
            raise NotFound("Appointment not found.")
        payload = AppointmentStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        wanted = payload.validated_data["status"]
        self.require_permissions(
            "dms.service_appointment.cancel"
            if wanted == AppointmentStatus.CANCELLED
            else "dms.service_appointment.update"
        )
        services.set_appointment_status(
            appointment_id=pk,
            actor_user_id=request.user.id,
            status=wanted,
            reason=payload.validated_data["reason"],
        )
        return Response(
            AppointmentRecordSerializer(selectors.get_appointment(appointment_id=pk)).data
        )


class AppointmentChoicesView(TenantAPIView):
    """
    The appointment form's pickers, on `dms.service_appointment.view`:

    - `work_order`: open work orders the person may see (`search`; `id` for
      one, the work order panel's "Schedule appointment");
    - `technician`: who may go for the work order named -- DMS people at its
      territory or under it (`work_order_id`, or `appointment_id` when editing);
    - `service`: that work order's SERVICE lines, each with the appointment that
      holds it (`booked_on`; the one being edited does not count).

    A work order or appointment the person may not see is not found.
    """

    required_permissions: ClassVar[list[str]] = ["dms.service_appointment.view"]

    def get(self, request: Request, org_slug: str, kind: str) -> Response:
        params = request.query_params
        if kind == "work_order":
            rows = selectors.appointment_work_order_choices(
                search=params.get("search", "").strip(),
                work_order_id=params.get("id") or None,
            )
            return Response(AppointmentWorkOrderChoiceSerializer(rows, many=True).data)
        if kind not in ("technician", "service"):
            raise NotFound("No such picker.")
        appointment_id = params.get("appointment_id") or None
        work_order = self._work_order(params.get("work_order_id"), appointment_id)
        if kind == "technician":
            people = dms_people_for_territory(
                organization=self.organization,
                territory_id=work_order.territory_id,
                include_below=True,
            )
            return Response(UnitPersonSerializer(people, many=True).data)
        return Response(
            selectors.appointment_service_choices(
                work_order=work_order, appointment_id=appointment_id
            )
        )

    @staticmethod
    def _work_order(work_order_id, appointment_id):
        try:
            if appointment_id:
                appointment = selectors.get_appointment(appointment_id=appointment_id)
                if appointment is not None:
                    return appointment.work_order
            elif work_order_id:
                work_order = selectors.get_work_order(work_order_id=work_order_id)
                if work_order is not None:
                    return work_order
        except DjangoValidationError:
            pass  # not an id at all: not found, like any other
        raise NotFound("Work order not found.")


# ---------------------------------------------------------------------------
# Service reports (Services -> Service Reports, 2026-12-08)
#
# Under `appointment-reports/`, because the old Site Services reports keep
# `service-reports/`. Screens say "Service Reports".
# ---------------------------------------------------------------------------


class _AppointmentReportView(TenantAPIView):
    """
    Shared by the report endpoints. NO `required_permissions` here: each view
    names its own (C66 -- a base class never supplies that default).
    """

    def record(self, pk):
        record = selectors.get_appointment_report(report_id=pk)
        if not record:
            raise NotFound("Service report not found.")
        return record

    def out(self, request: Request, record) -> dict:
        return AppointmentReportRecordSerializer(
            record,
            context={
                "files_base": (
                    f"/api/v1/orgs/{self.organization.slug}/dms/site-services/appointment-reports"
                ),
                "org_slug": self.organization.slug,
                "may_sign": "dms.service_report.sign" in permissions_for(self.membership),
                "user_id": request.user.id,
            },
        ).data

    def fresh(self, request: Request, pk) -> Response:
        return Response(self.out(request, self.record(pk)))


class AppointmentReportListView(_AppointmentReportView):
    """
    Services -> Service Reports. GET: the list (`search`, `status`,
    `appointment_id`, `work_order_id`). POST {appointment_id}: write the
    report of a visit in progress -- filed where the appointment lives.
    """

    required_permissions: ClassVar[list[str]] = ["dms.service_report.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.service_report.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        params = request.query_params
        rows = selectors.list_appointment_reports(
            search=params.get("search", "").strip(),
            status=params.get("status", ""),
            appointment_id=params.get("appointment_id") or None,
            work_order_id=params.get("work_order_id") or None,
        )
        return Response([self.out(request, row) for row in rows])

    def post(self, request: Request, org_slug: str) -> Response:
        payload = AppointmentReportCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        made = services.create_appointment_report(
            appointment_id=payload.validated_data["appointment_id"],
            actor_user_id=request.user.id,
        )
        return Response(self.out(request, self.record(made.id)), status=status.HTTP_201_CREATED)


class AppointmentReportDetailView(_AppointmentReportView):
    """One report: GET; PATCH a draft (findings, remarks, lines -- what is sent)."""

    required_permissions: ClassVar[list[str]] = ["dms.service_report.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"PATCH": ["dms.service_report.update"]}

    def get(self, request: Request, org_slug: str, pk) -> Response:
        return self.fresh(request, pk)

    def patch(self, request: Request, org_slug: str, pk) -> Response:
        self.record(pk)
        payload = AppointmentReportWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        services.update_appointment_report(
            report_id=pk,
            actor_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=territory_of(AppointmentReport, pk),
            )
        )
        return self.fresh(request, pk)


class AppointmentReportItemChoicesView(TenantAPIView):
    """
    GET: the items a report line may be (`search`) -- active items, as a work
    order's lines -- on `dms.service_report.view`: whoever writes reports may
    not hold the work order or item permissions.
    """

    required_permissions: ClassVar[list[str]] = ["dms.service_report.view"]

    def get(self, request: Request, org_slug: str) -> Response:
        rows = selectors.work_order_item_choices(
            search=request.query_params.get("search", "").strip(),
            fits=picker_fit(self.organization, request),
        )
        return Response(ProductPresetReadSerializer(rows, many=True).data)


class AppointmentReportPhotoListView(_AppointmentReportView):
    """POST (multipart `file`, `caption`): a photo on a draft -- `update` beside `view`."""

    required_permissions: ClassVar[list[str]] = [
        "dms.service_report.view",
        "dms.service_report.update",
    ]
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        self.record(pk)
        payload = AppointmentReportPhotoSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.add_report_photo(
            report_id=pk,
            actor_user_id=request.user.id,
            file=payload.validated_data["file"],
            caption=payload.validated_data.get("caption", ""),
        )
        return Response(self.out(request, self.record(pk)), status=status.HTTP_201_CREATED)


class AppointmentReportPhotoDetailView(_AppointmentReportView):
    """DELETE: a photo off a draft, its file with it -- `update` beside `view`."""

    required_permissions: ClassVar[list[str]] = [
        "dms.service_report.view",
        "dms.service_report.update",
    ]

    def delete(self, request: Request, org_slug: str, pk, photo_id) -> Response:
        self.record(pk)
        services.delete_report_photo(
            report_id=pk, photo_id=photo_id, actor_user_id=request.user.id
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class AppointmentReportSignView(_AppointmentReportView):
    """
    POST {signer, signature, customer_name?}: sign ON THE DEVICE -- the
    technician first, then the customer, whose signature locks the report and
    completes the visit. `sign` beside `view`.
    """

    required_permissions: ClassVar[list[str]] = [
        "dms.service_report.view",
        "dms.service_report.sign",
    ]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        self.record(pk)
        payload = AppointmentReportSignSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        if data["signer"] == "technician":
            services.sign_as_technician(
                report_id=pk, actor_user_id=request.user.id, signature=data["signature"]
            )
        else:
            services.sign_as_customer(
                report_id=pk,
                actor_user_id=request.user.id,
                customer_name=data.get("customer_name", ""),
                signature=data["signature"],
            )
        return self.fresh(request, pk)


class AppointmentReportSignLinkView(_AppointmentReportView):
    """
    POST: a NEW sign link for a customer who was not there (the old one stops
    working), valid seven days -- `sign` beside `view`. The record carries it
    (`sign_link`) for whoever may sign, while it is valid.
    """

    required_permissions: ClassVar[list[str]] = [
        "dms.service_report.view",
        "dms.service_report.sign",
    ]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        self.record(pk)
        services.issue_sign_link(report_id=pk, actor_user_id=request.user.id)
        return self.fresh(request, pk)


class AppointmentReportReopenView(_AppointmentReportView):
    """POST {reason}: a signed report back to a draft, its visit back in progress."""

    required_permissions: ClassVar[list[str]] = [
        "dms.service_report.view",
        "dms.service_report.reopen",
    ]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        self.record(pk)
        payload = AppointmentReportReopenSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.reopen_appointment_report(
            report_id=pk, actor_user_id=request.user.id, reason=payload.validated_data["reason"]
        )
        return self.fresh(request, pk)


_SIGNATURE_FILES = {
    "technician-signature": "technician_signature",
    "customer-signature": "customer_signature",
}


class AppointmentReportFileView(_AppointmentReportView):
    """
    GET a report's SIGNATURE or PHOTO (Q48, 2026-12-08) -- the ONLY way to see
    one. The person must hold `view` and see the report (another dealership's
    is a 404, as if it did not exist); the file must be that report's. Then
    `private_file_response()` sends it: Django in development, Nginx through
    `X-Accel-Redirect` in production. No file has an address of its own.
    """

    required_permissions: ClassVar[list[str]] = ["dms.service_report.view"]

    def get(self, request: Request, org_slug: str, pk, kind: str = "", photo_id=None):
        record = self.record(pk)
        if photo_id is not None:
            photo = next((p for p in record.photos.all() if p.id == photo_id), None)
            if photo is None:
                raise NotFound("Photo not found.")
            return private_file_response(photo.file)
        field = _SIGNATURE_FILES.get(kind)
        file = getattr(record, field) if field else None
        if not file:
            raise NotFound("File not found.")
        return private_file_response(file)


class AppointmentReportPdfView(_AppointmentReportView):
    """
    GET the report AS A PDF (the owner, 2026-12-09) -- for View PDF (the
    preview) and Download PDF. The same checks as its files: `view`, and the
    report visible (the territory wall and the visit's people; anybody else gets
    a 404). BUILT IN MEMORY ON EACH REQUEST and never saved (the owner: "create
    pdf at the time of download, without saving any pdf in my server"); sent
    as an attachment, never cached, sandboxed if opened on its own.
    """

    required_permissions: ClassVar[list[str]] = ["dms.service_report.view"]

    def get(self, request: Request, org_slug: str, pk):
        from django.http import HttpResponse

        from core.accounts.models import User

        from ..report_pdf import build_report_pdf

        record = self.record(pk)
        wanted = {
            str(uid)
            for uid in (
                record.appointment.technician_user_id,
                record.technician_signed_by_user_id,
            )
            if uid
        }
        names = {
            str(user.id): f"{user.first_name} {user.last_name}".strip() or user.email
            for user in User.objects.using("default").filter(id__in=wanted)
        }
        pdf = build_report_pdf(record, organisation_name=self.organization.name, names=names)
        response = HttpResponse(pdf, content_type="application/pdf")
        filename = record.sr_no.replace("/", "-") + ".pdf"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["Cache-Control"] = "private, no-store"
        response["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return response


# ---------------------------------------------------------------------------
# The SIGN LINK (2026-12-08): the customer, signed in as nobody. THE TOKEN IS
# THE CREDENTIAL -- valid seven days, single use, replaced by a new one -- and
# reaches ONE report: to read it, see its photos and the technician's
# signature, and sign. Slowed per address (`sign_link`, 60 an hour). Anything
# wrong with the link -- unknown, expired, replaced, used -- is a plain 404.
# ---------------------------------------------------------------------------


class _PublicReportView(APIView):
    authentication_classes: ClassVar[list] = []
    permission_classes: ClassVar[list] = []
    throttle_classes: ClassVar[list] = [ScopedRateThrottle]
    throttle_scope = "sign_link"

    def run(self, org_slug: str, work):
        """
        `work(organization)` for this link's organisation, with nobody's walls
        (the token is the reach) and its closed territories read only (C63).
        An organisation that does not exist is the same 404 as a bad link.
        """
        organization = Organization.objects.filter(slug=org_slug).first()
        if organization is None or not organization.is_ready:
            raise NotFound("Sign link not found.")
        token = closed_territories.set(services.closed_territory_ids(organization))
        try:
            with territory_scope(None), people_scope(None):
                return work(organization)
        finally:
            closed_territories.reset(token)

    def report(self, token):
        seen = services.report_for_sign_token(token)
        return selectors.list_appointment_reports().get(id=seen.id)


class PublicAppointmentReportView(_PublicReportView):
    """GET: the report to sign, as the customer sees it."""

    def get(self, request: Request, org_slug: str, token) -> Response:
        def work(organization):
            record = self.report(token)
            return PublicAppointmentReportSerializer(
                record,
                context={
                    "organisation_name": organization.name,
                    "files_base": (
                        f"/api/v1/orgs/{org_slug}/dms/site-services/public/"
                        f"appointment-report/{token}/files"
                    ),
                },
            ).data

        return Response(self.run(org_slug, work))


class PublicAppointmentReportSignView(_PublicReportView):
    """POST {customer_name, signature}: the customer signs; the visit completes; the link dies."""

    def post(self, request: Request, org_slug: str, token) -> Response:
        payload = PublicSignSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        def work(organization):
            signed = services.sign_by_link(
                token=token,
                customer_name=payload.validated_data["customer_name"],
                signature=payload.validated_data["signature"],
            )
            return {"sr_no": signed.sr_no, "signed": True}

        return Response(self.run(org_slug, work))


class PublicAppointmentReportFileView(_PublicReportView):
    """GET the technician's signature or a photo of the report the link opens -- nothing else."""

    def get(self, request: Request, org_slug: str, token, photo_id=None):
        def work(organization):
            record = self.report(token)
            if photo_id is not None:
                photo = next((p for p in record.photos.all() if p.id == photo_id), None)
                if photo is None:
                    raise NotFound("Photo not found.")
                return private_file_response(photo.file)
            if not record.technician_signature:
                raise NotFound("File not found.")
            return private_file_response(record.technician_signature)

        return self.run(org_slug, work)


class ServicesOwnerChoicesView(TenantAPIView):
    """
    GET: who a Services form's OWNER picker offers (the owner, 2026-12-09) --
    the people who can see the record's territory, by name. For anybody who may make or change
    a Services record. (Scheduled Maintenance's owner has its own choices:
    somebody who can see the schedule's territory, as before.)
    """

    # Nothing required on its own: any one of the Services writes below opens it.
    required_permissions: ClassVar[list[str]] = []
    required_any_permission: ClassVar[list[str]] = [
        "dms.asset.create",
        "dms.asset.update",
        "dms.request.create",
        "dms.request.update",
        "dms.work_order.create",
        "dms.work_order.update",
        "dms.service_appointment.create",
        "dms.service_appointment.update",
        "dms.service_report.update",
        "dms.amc_plan.create",
        "dms.amc_plan.update",
    ]

    def get(self, request: Request, org_slug: str) -> Response:
        # WHO MAY OWN IT (2026-12-09): people who can see the record's territory
        # -- the one it is filed at (`territory_id`: an existing record's, or its
        # parent's), else where a new one of yours would be filed. Unsure where
        # (several places, none chosen): every DMS person; the save checks.
        territory_id = request.query_params.get("territory_id") or None
        if territory_id is None:
            try:
                territory_id = self.home_for(WorkOrder)
            except ConflictError:
                territory_id = None
        return Response(owner_choices(self.organization, territory_id))
