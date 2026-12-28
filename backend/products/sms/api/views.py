"""
SMS's own API views (Service Management System; the owner, 2026-12-16).

SMS owns Services -- Assets, Requests, Work Orders, Service Appointments,
Service Reports, AMC Plans, Scheduled Maintenance -- and has its OWN views for
them here, named `Sms*`, plus its own Items and Customers views over the shared
item and customer tables. Nothing here forwards to a DMS view. The business
rules live in `products.sms.site_services` (services / selectors / models).
"""

from __future__ import annotations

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
from core.api import TenantAPIView
from core.organizations.models import Organization, Territory
from core.organizations.selectors import (
    people_for_territory,
    people_seeing_territory,
    permissions_for,
)
from core.permissions.models import AppCode
from products.shared.api.serializers import (
    CustomerSerializer,
    CustomerWriteSerializer,
    ItemReadSerializer,
    ItemStatusSerializer,
    ItemWriteSerializer,
    ProductPresetReadSerializer,
)
from products.shared.dates import quote_today
from products.shared.item_places import at_the_organisation, filing_place, item_root, picker_fit
from products.shared.models import Customer
from products.shared.owners import owner_choices, territory_of, with_checked_owner
from products.shared.selectors import amc_types as amc_type_selectors
from products.shared.selectors import customers as customer_selectors
from products.shared.selectors import items as item_selectors
from products.shared.services import amc_types as amc_type_services
from products.shared.services import customers as customer_services
from products.shared.services import items as item_services
from products.sms import selectors as sms_selectors
from products.sms.api.serializers import (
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
    ContactPickerSerializer,
    MaintenancePlanChoiceSerializer,
    MaintenanceScheduleRecordSerializer,
    MaintenanceScheduleStatusSerializer,
    MaintenanceScheduleWriteSerializer,
    MaintenanceVisitActionSerializer,
    PublicAppointmentReportSerializer,
    PublicSignSerializer,
    ReportItemChoiceSerializer,
    RequestAssetChoiceSerializer,
    RequestRecordSerializer,
    RequestStatusSerializer,
    RequestWriteSerializer,
    SmsCustomerSerializer,
    UnitPersonSerializer,
    WorkOrderRecordSerializer,
    WorkOrderStatusSerializer,
    WorkOrderWriteSerializer,
)
from products.sms.site_services import selectors, services
from products.sms.site_services.models import (
    AmcPlan,
    AmcPlanStatus,
    AppointmentReport,
    AppointmentStatus,
    Asset,
    MaintenanceScheduleStatus,
    RequestStatus,
    ServiceAppointment,
    ServiceRequest,
    WorkOrder,
    WorkOrderStatus,
)
from shared.base_models import (
    allowed_territories,
    closed_territories,
    people_scope,
    territory_scope,
)
from shared.exceptions import ConflictError


class SmsAPIView(TenantAPIView):
    """
    Every SMS endpoint's base (the owner, 2026-12-16: SMS has its own views).

    SMS'S OWN PERMISSIONS, `sms.*` (`permissions/0056`, 2026-12-24): the 34 that
    were DMS's Services', and SMS's own for its customers, items, AMC types and
    dashboard, so somebody in SMS needs no DMS role. NO DEFAULT HERE: each view
    names its own (C66).

    THE RECORDS FOLLOW THE PERSON'S OWN SMS GRANT (`app_code`, the owner
    2026-12-24): its place, the territories ticked for them IN SMS, and the
    position they hold there decide what is seen, and its place where a new
    record is filed. DMS's decides nothing here. Somebody placed nowhere sees
    nothing and files nothing (409), as in DMS.

    CUSTOMERS GO BY TERRITORY ALONE: in SMS a person sees every customer of the
    territories they see, whoever added it (the owner, 2026-12-24) -- a service
    desk answers for them all. In DMS a customer is still its creator's.
    """

    app_code: str = AppCode.SMS
    by_territory_only: ClassVar[frozenset[str]] = frozenset({Customer._meta.label_lower})


class SmsDashboardView(SmsAPIView):
    """
    SMS's Dashboard (the owner, 2026-12-24): the service desk's numbers for today.
    A part about a section this person may not open is `null`: the dashboard is
    not a way round that section's own `view`.
    """

    required_permissions: ClassVar[list[str]] = ["sms.dashboard.view"]

    def get(self, request: Request, org_slug: str) -> Response:
        held = permissions_for(self.membership)
        sees = {
            code.split(".")[1]
            for code in held
            if code.startswith("sms.") and code.endswith(".view")
        }
        return Response(sms_selectors.dashboard(today=quote_today(), sees=sees))


class SmsAssetListView(SmsAPIView):
    """
    Services -> Assets. GET: the list (`search`, `status`, `item_id`,
    `customer_id`, `contact_id`). POST: New Asset, filed where the person files.
    """

    required_permissions: ClassVar[list[str]] = ["sms.asset.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["sms.asset.create"]}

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
                self,
                payload.validated_data,
                territory_id=self.home_for(Asset),
            ),
        )
        record = selectors.get_asset(asset_id=asset.id)
        return Response(AssetRecordSerializer(record).data, status=status.HTTP_201_CREATED)


class SmsAssetDetailView(SmsAPIView):
    """One asset: GET, PATCH (only the fields sent change), DELETE."""

    required_permissions: ClassVar[list[str]] = ["sms.asset.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["sms.asset.update"],
        "DELETE": ["sms.asset.delete"],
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
                self,
                payload.validated_data,
                record=(Asset, pk),
            ),
        )
        return Response(AssetRecordSerializer(self._record(pk)).data)

    def delete(self, request: Request, org_slug: str, pk) -> Response:
        self._record(pk)
        services.delete_asset(asset_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SmsAssetChoicesView(SmsAPIView):
    """
    The asset form's pickers: `kind` = item | customer | contact, `search`.
    On `sms.asset.view` -- whoever may add or edit an asset holds it (C79 rule
    5) and may not hold `sms.item.view` / `sms.customer.view`.
    """

    required_permissions: ClassVar[list[str]] = ["sms.asset.view"]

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
            narrowed["fits"] = picker_fit(self, request)
        rows = choose(search=request.query_params.get("search", "").strip(), **narrowed)
        return Response(serializer(rows, many=True).data)


class SmsRequestListView(SmsAPIView):
    """
    Services -> Requests. GET: the list (`search`, `status`, `customer_id`,
    `contact_id`, `asset_id`). POST: New Request, filed where the person files.
    """

    required_permissions: ClassVar[list[str]] = ["sms.request.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["sms.request.create"]}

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
                self,
                payload.validated_data,
                territory_id=self.home_for(ServiceRequest),
            ),
        )
        record = selectors.get_request(request_id=made.id)
        return Response(RequestRecordSerializer(record).data, status=status.HTTP_201_CREATED)


class SmsRequestDetailView(SmsAPIView):
    """One request: GET, PATCH (only what is sent; open requests only), DELETE (New only)."""

    required_permissions: ClassVar[list[str]] = ["sms.request.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["sms.request.update"],
        "DELETE": ["sms.request.delete"],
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
                self,
                payload.validated_data,
                record=(ServiceRequest, pk),
            ),
        )
        return Response(RequestRecordSerializer(self._record(pk)).data)

    def delete(self, request: Request, org_slug: str, pk) -> Response:
        self._record(pk)
        services.delete_request(request_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SmsRequestStatusView(SmsAPIView):
    """
    POST {status, reason}: move a request along. Cancelling needs
    `sms.request.cancel`; every other move (In Progress, Completed, taking it
    back) `sms.request.update` -- which one depends on what is sent, so it is
    checked here (`require_permissions`), beside the page's `view`.
    """

    required_permissions: ClassVar[list[str]] = ["sms.request.view"]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        if not selectors.get_request(request_id=pk):
            raise NotFound("Request not found.")
        payload = RequestStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        wanted = payload.validated_data["status"]
        self.require_permissions(
            "sms.request.cancel" if wanted == RequestStatus.CANCELLED else "sms.request.update"
        )
        services.set_request_status(
            request_id=pk,
            actor_user_id=request.user.id,
            status=wanted,
            reason=payload.validated_data["reason"],
        )
        return Response(RequestRecordSerializer(selectors.get_request(request_id=pk)).data)


class SmsRequestChoicesView(SmsAPIView):
    """
    The request form's pickers: `kind` = asset | customer | contact, `search`.
    On `sms.request.view`: whoever raises requests may not hold
    `sms.asset.view` or `sms.customer.view`. An asset brings its customer and
    address, so picking one fills the rest (the owner, 2026-12-01).
    """

    required_permissions: ClassVar[list[str]] = ["sms.request.view"]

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
            narrowed["fits"] = picker_fit(self, request)
        rows = choose(search=request.query_params.get("search", "").strip(), **narrowed)
        return Response(serializer(rows, many=True).data)


class SmsWorkOrderListView(SmsAPIView):
    """
    Services -> Work Orders. GET: the list (`search`, `status`, `customer_id`,
    `asset_id`, `request_id`). POST: a work order made DIRECTLY (no request),
    filed where the person files.
    """

    required_permissions: ClassVar[list[str]] = ["sms.work_order.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["sms.work_order.create"]}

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
                self,
                payload.validated_data,
                territory_id=self.home_for(WorkOrder),
            ),
        )
        record = selectors.get_work_order(work_order_id=made.id)
        return Response(WorkOrderRecordSerializer(record).data, status=status.HTTP_201_CREATED)


class SmsWorkOrderDetailView(SmsAPIView):
    """One work order: GET, PATCH (only what is sent; open ones only), DELETE (New only)."""

    required_permissions: ClassVar[list[str]] = ["sms.work_order.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["sms.work_order.update"],
        "DELETE": ["sms.work_order.delete"],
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
                self,
                payload.validated_data,
                record=(WorkOrder, pk),
            ),
        )
        return Response(WorkOrderRecordSerializer(self._record(pk)).data)

    def delete(self, request: Request, org_slug: str, pk) -> Response:
        self._record(pk)
        services.delete_work_order(work_order_id=pk, actor_user_id=request.user.id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SmsWorkOrderStatusView(SmsAPIView):
    """
    POST {status, reason}: move a work order along (by hand until appointments
    exist). Cancelling needs `sms.work_order.cancel`; every other move
    `sms.work_order.update` -- which one depends on what is sent, so it is
    checked here, beside the page's `view`. Its request follows.
    """

    required_permissions: ClassVar[list[str]] = ["sms.work_order.view"]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        if not selectors.get_work_order(work_order_id=pk):
            raise NotFound("Work order not found.")
        payload = WorkOrderStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        wanted = payload.validated_data["status"]
        self.require_permissions(
            "sms.work_order.cancel"
            if wanted == WorkOrderStatus.CANCELLED
            else "sms.work_order.update"
        )
        services.set_work_order_status(
            work_order_id=pk,
            actor_user_id=request.user.id,
            status=wanted,
            reason=payload.validated_data["reason"],
        )
        return Response(WorkOrderRecordSerializer(selectors.get_work_order(work_order_id=pk)).data)


class SmsRequestConvertView(SmsAPIView):
    """
    POST: CONVERT a request TO A WORK ORDER (2026-12-02). Seeing the request
    (`sms.request.view`) and creating work orders (`sms.work_order.create`).
    The body is New Work Order's form, filled in from the request (2026-12-04):
    every key optional, one not sent keeps the request's value; the customer is
    the request's. Answers with the new work order, which the screen opens.
    """

    required_permissions: ClassVar[list[str]] = ["sms.request.view", "sms.work_order.create"]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        if not selectors.get_request(request_id=pk):
            raise NotFound("Request not found.")
        payload = WorkOrderWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        made = services.convert_request_to_work_order(
            request_id=pk,
            actor_user_id=request.user.id,
            **with_checked_owner(
                self,
                payload.validated_data,
                territory_id=territory_of(ServiceRequest, pk),
            ),
        )
        record = selectors.get_work_order(work_order_id=made.id)
        return Response(WorkOrderRecordSerializer(record).data, status=status.HTTP_201_CREATED)


class SmsWorkOrderChoicesView(SmsAPIView):
    """
    The work order form's pickers: `kind` = asset | customer | contact | item,
    `search`. On `sms.work_order.view`: whoever makes work orders may not hold
    the asset, customer or request permissions.

    `item` COMES WITH PRICES, so it also needs `create` or `update`: a
    technician who may see their job's work order never fills in the form (the
    owner, 2026-12-26: no prices for them).
    """

    required_permissions: ClassVar[list[str]] = ["sms.work_order.view"]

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
            writes = {"sms.work_order.create", "sms.work_order.update"}
            if not writes & permissions_for(self.membership):
                self.require_permissions("sms.work_order.update")
            # R3: `?territory=<id>` -- only items that fit a record filed there.
            narrowed["fits"] = picker_fit(self, request)
        rows = choose(search=request.query_params.get("search", "").strip(), **narrowed)
        return Response(serializer(rows, many=True).data)


def _plan_out(request: Request, record):
    """A plan record; the request makes its type's document addresses whole."""
    return AmcPlanRecordSerializer(record, context={"request": request}).data


def _type_out(request: Request, record, many: bool = False):
    context = {"request": request, "amc_type_use": amc_type_services.amc_type_use()}
    return AmcTypeRecordSerializer(record, many=many, context=context).data


class SmsAmcPlanListView(SmsAPIView):
    """
    Services -> AMC Plans. GET: the list (`search`, `customer_id`, `asset_id`).
    POST: a new plan, filed where the person files (`home_for`).
    """

    required_permissions: ClassVar[list[str]] = ["sms.amc_plan.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["sms.amc_plan.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        params = request.query_params
        rows = selectors.list_amc_plans(
            search=params.get("search", "").strip(),
            customer_id=params.get("customer_id") or None,
            asset_id=params.get("asset_id") or None,
        )
        return Response(AmcPlanRecordSerializer(rows, many=True, context={"request": request}).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = AmcPlanWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        made = services.create_amc_plan(
            territory_id=self.home_for(AmcPlan),
            actor_user_id=request.user.id,
            **with_checked_owner(
                self,
                payload.validated_data,
                territory_id=self.home_for(AmcPlan),
            ),
        )
        record = selectors.get_amc_plan(plan_id=made.id)
        return Response(_plan_out(request, record), status=status.HTTP_201_CREATED)


class SmsAmcPlanDetailView(SmsAPIView):
    """One plan: GET, PATCH (only what is sent; live ones only), DELETE (no visit done)."""

    required_permissions: ClassVar[list[str]] = ["sms.amc_plan.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["sms.amc_plan.update"],
        "DELETE": ["sms.amc_plan.delete"],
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
                self,
                payload.validated_data,
                record=(AmcPlan, pk),
            ),
        )
        return Response(_plan_out(request, self._record(pk)))

    def delete(self, request: Request, org_slug: str, pk) -> Response:
        self._record(pk)
        services.delete_amc_plan(plan_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SmsAmcPlanStatusView(SmsAPIView):
    """
    POST {status, reason}: CANCELLED cancels (`sms.amc_plan.cancel`, a reason
    required); ACTIVE takes a cancelled plan back (`sms.amc_plan.update`) --
    which one depends on what is sent, so it is checked here, beside the
    page's `view`.
    """

    required_permissions: ClassVar[list[str]] = ["sms.amc_plan.view"]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        if not selectors.get_amc_plan(plan_id=pk):
            raise NotFound("AMC plan not found.")
        payload = AmcPlanStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        wanted = payload.validated_data["status"]
        if wanted == AmcPlanStatus.CANCELLED:
            self.require_permissions("sms.amc_plan.cancel")
            services.cancel_amc_plan(
                plan_id=pk, actor_user_id=request.user.id, reason=payload.validated_data["reason"]
            )
        else:
            self.require_permissions("sms.amc_plan.update")
            services.restore_amc_plan(plan_id=pk, actor_user_id=request.user.id)
        return Response(_plan_out(request, selectors.get_amc_plan(plan_id=pk)))


class SmsAmcPlanChoicesView(SmsAPIView):
    """
    The AMC plan form's pickers, on `sms.amc_plan.view` (whoever makes plans may
    not hold the asset or customer permissions): `customer`; `asset` -- the
    picked customer's active assets (`customer_id`); `type` -- the ACTIVE AMC
    types with their clauses, which a new plan copies (2026-12-07). `search`
    narrows the first two.
    """

    required_permissions: ClassVar[list[str]] = ["sms.amc_plan.view"]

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
        ACTIVE types that fit the plan's territory (R4: its own and the
        organisation's shared ones):
        an existing plan's (`plan_id`, Edit), else where a new plan from this
        person is filed (`home_for`). Nowhere to file: none.
        """
        plan_id = request.query_params.get("plan_id")
        if plan_id:
            plan = selectors.get_amc_plan(plan_id=plan_id)
            if not plan:
                raise NotFound("AMC plan not found.")
            return amc_type_selectors.amc_type_choices(territory_id=plan.territory_id)
        try:
            home = self.home_for(AmcPlan)
        except ConflictError:
            home = None
        return amc_type_selectors.amc_type_choices(territory_id=home)


class _SmsAmcTypeView(SmsAPIView):
    """FILED AT A TERRITORY, THE ORGANISATION'S SHARED OR NOT (R4, 2026-12-19): a
    person sees the types of the place they work at and the shared ones, and
    changes only the former; the owner sees and changes all."""

    def record(self, pk):
        record = amc_type_selectors.get_amc_type(type_id=pk)
        if not record:
            raise NotFound("AMC type not found.")
        return record


class SmsAmcTypeListView(_SmsAmcTypeView):
    """
    Masters -> AMC Types. GET: the types this person sees, active or not.
    POST: a new one, at the territory chosen (`territory_id`) or their own.
    """

    required_permissions: ClassVar[list[str]] = ["sms.amc_type.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["sms.amc_type.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        rows = amc_type_selectors.list_amc_types(fits=amc_type_selectors.visible_amc_types_q())
        return Response(_type_out(request, rows, many=True))

    def post(self, request: Request, org_slug: str) -> Response:
        payload = AmcTypeWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        # As a new item (`filing_place()`): the owner chooses, anybody else's goes
        # where they work; a type of the organisation's is filed at the root.
        territory_id = (
            filing_place(self, request, data.pop("territory_id", None), what="an AMC type")
            or item_root()
        )
        made = amc_type_services.create_amc_type(
            territory_id=territory_id, actor_user_id=request.user.id, **data
        )
        record = self.record(made.id)
        return Response(
            _type_out(request, record),
            status=status.HTTP_201_CREATED,
        )


class SmsMaintenanceScheduleListView(SmsAPIView):
    """
    Services -> Scheduled Maintenance. GET: the list (`search`, `status`,
    `customer_id`, `plan_id`, `asset_id` -- the plan's and the asset's panels
    ask for theirs). POST: a new schedule. It LIVES WHERE ITS PLAN LIVES (the
    owner, 2026-12-07), so the service files it, not `home_for`.
    """

    required_permissions: ClassVar[list[str]] = ["sms.maintenance_schedule.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": ["sms.maintenance_schedule.create"]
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


class SmsMaintenanceScheduleDetailView(SmsAPIView):
    """One schedule: GET, PATCH (what is sent; Active ones only), DELETE (no work order made)."""

    required_permissions: ClassVar[list[str]] = ["sms.maintenance_schedule.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["sms.maintenance_schedule.update"],
        "DELETE": ["sms.maintenance_schedule.delete"],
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


class SmsMaintenanceScheduleStatusView(SmsAPIView):
    """
    POST {status, reason}: CANCELLED cancels (`sms.maintenance_schedule.cancel`,
    a reason required); ACTIVE takes a cancelled schedule back
    (`sms.maintenance_schedule.update`) -- which one depends on what is sent,
    so it is checked here, beside the page's `view`.
    """

    required_permissions: ClassVar[list[str]] = ["sms.maintenance_schedule.view"]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        if not selectors.get_maintenance_schedule(schedule_id=pk):
            raise NotFound("Scheduled maintenance not found.")
        payload = MaintenanceScheduleStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        if payload.validated_data["status"] == MaintenanceScheduleStatus.CANCELLED:
            self.require_permissions("sms.maintenance_schedule.cancel")
            services.cancel_maintenance_schedule(
                schedule_id=pk,
                actor_user_id=request.user.id,
                reason=payload.validated_data["reason"],
            )
        else:
            self.require_permissions("sms.maintenance_schedule.update")
            services.restore_maintenance_schedule(schedule_id=pk, actor_user_id=request.user.id)
        record = selectors.get_maintenance_schedule(schedule_id=pk)
        return Response(MaintenanceScheduleRecordSerializer(record).data)


class SmsMaintenanceVisitActionView(SmsAPIView):
    """
    POST {date, action, on_date?, reason?} -- a MISSED visit (the owner,
    2026-12-08): `make` makes its work order and unassigned appointment late,
    dated `on_date`, in the owner's name; `skip` records that it
    will not happen, with a reason; `undo_skip` makes a skipped one missed
    again. All three change the schedule: `sms.maintenance_schedule.update`
    beside the page's `view` (C81). Answers with the schedule.
    """

    required_permissions: ClassVar[list[str]] = [
        "sms.maintenance_schedule.view",
        "sms.maintenance_schedule.update",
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


class SmsMaintenanceScheduleChoicesView(SmsAPIView):
    """
    The schedule form's pickers, on `sms.maintenance_schedule.view` (whoever
    makes schedules may not hold the plan, asset or item permissions), in the
    form's order: `customer`; `plan` -- that customer's LIVE plans
    (`customer_id`); `asset` -- the picked plan's assets (`plan_id`); `item`
    -- the template's lines. `search` narrows each. `owner` (2026-12-08)
    -- who may be the owner for the picked plan (`plan_id`): the
    people placed at its territory or above it, and the owner.
    """

    required_permissions: ClassVar[list[str]] = ["sms.maintenance_schedule.view"]

    PICKERS: ClassVar[dict] = {
        "customer": (selectors.asset_customer_choices, AssetCustomerChoiceSerializer, None),
        "plan": (
            selectors.maintenance_plan_choices,
            MaintenancePlanChoiceSerializer,
            "customer_id",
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
            people = people_seeing_territory(
                organization=self.organization,
                app=self.app_code,
                territory_id=plan.territory_id,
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
            narrowed["fits"] = picker_fit(self, request)
        rows = choose(search=request.query_params.get("search", "").strip(), **narrowed)
        return Response(serializer(rows, many=True).data)


class SmsAppointmentListView(SmsAPIView):
    """
    Services -> Service Appointments. GET: the list (`when` = today |
    upcoming | overdue, `status`, `work_order_id`, `technician_user_id`,
    `search`). POST: a new appointment for an open work order -- filed at its
    technician's place, so the service decides where it lives, not `home_for`.
    """

    required_permissions: ClassVar[list[str]] = ["sms.service_appointment.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": ["sms.service_appointment.create"]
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
                self,
                payload.validated_data,
                territory_id=territory_of(WorkOrder, payload.validated_data.get("work_order_id")),
            ),
        )
        record = selectors.saved_appointment(made)
        return Response(AppointmentRecordSerializer(record).data, status=status.HTTP_201_CREATED)


class SmsAppointmentDetailView(SmsAPIView):
    """One appointment: GET, PATCH (only what is sent; open ones only), DELETE (Scheduled only)."""

    required_permissions: ClassVar[list[str]] = ["sms.service_appointment.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["sms.service_appointment.update"],
        "DELETE": ["sms.service_appointment.delete"],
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
                self,
                payload.validated_data,
                record=(ServiceAppointment, pk),
            ),
        )
        # A new technician may move it out of this person's sight; they still
        # see what they just saved.
        record = selectors.saved_appointment(changed)
        return Response(AppointmentRecordSerializer(record).data)

    def delete(self, request: Request, org_slug: str, pk) -> Response:
        self._record(pk)
        services.delete_appointment(appointment_id=pk, actor_user_id=request.user.id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SmsAppointmentStatusView(SmsAPIView):
    """
    POST {status, reason}: start, complete, cancel or take back an appointment.
    STARTING a scheduled visit needs `sms.service_appointment.start` (the owner,
    2026-12-26: a technician starts visits without being able to edit them);
    cancelling `...cancel`; every other move `...update` -- which one depends on
    what is sent and where the visit stands, so it is checked here, beside the
    page's `view`. Starting one moves a New work order to In Progress.
    """

    required_permissions: ClassVar[list[str]] = ["sms.service_appointment.view"]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        appointment = selectors.get_appointment(appointment_id=pk)
        if not appointment:
            raise NotFound("Appointment not found.")
        payload = AppointmentStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        wanted = payload.validated_data["status"]
        needed = "sms.service_appointment.update"
        if wanted == AppointmentStatus.CANCELLED:
            needed = "sms.service_appointment.cancel"
        elif (appointment.status, wanted) == (
            AppointmentStatus.SCHEDULED,
            AppointmentStatus.IN_PROGRESS,
        ):
            needed = "sms.service_appointment.start"
        self.require_permissions(needed)
        services.set_appointment_status(
            appointment_id=pk,
            actor_user_id=request.user.id,
            status=wanted,
            reason=payload.validated_data["reason"],
        )
        return Response(
            AppointmentRecordSerializer(selectors.get_appointment(appointment_id=pk)).data
        )


class SmsAppointmentChoicesView(SmsAPIView):
    """
    The appointment form's pickers, on `sms.service_appointment.view`:

    - `work_order`: open work orders the person may see (`search`; `id` for
      one, the work order panel's "Schedule appointment");
    - `technician`: who may go for the work order named -- SMS people at its
      territory or under it, in the territories the person choosing sees
      (`work_order_id`, or `appointment_id` when editing);
    - `service`: that work order's SERVICE lines, each with the appointment that
      holds it (`booked_on`; the one being edited does not count).

    A work order or appointment the person may not see is not found.
    """

    required_permissions: ClassVar[list[str]] = ["sms.service_appointment.view"]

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
            people = people_for_territory(
                organization=self.organization,
                app=self.app_code,
                territory_id=work_order.territory_id,
                include_below=True,
                seen=allowed_territories.get(),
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


class _SmsAppointmentReportView(SmsAPIView):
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
                "files_base": (f"/api/v1/orgs/{self.organization.slug}/sms/appointment-reports"),
                "org_slug": self.organization.slug,
                # The service still allows only the visit's technician.
                "may_sign": "sms.service_report.sign" in permissions_for(self.membership),
                "user_id": request.user.id,
            },
        ).data

    def fresh(self, request: Request, pk) -> Response:
        return Response(self.out(request, self.record(pk)))


class SmsAppointmentReportListView(_SmsAppointmentReportView):
    """
    Services -> Service Reports. GET: the list (`search`, `status`,
    `appointment_id`, `work_order_id`). POST {appointment_id}: write the
    report of a visit in progress -- filed where the appointment lives.
    """

    required_permissions: ClassVar[list[str]] = ["sms.service_report.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["sms.service_report.create"]}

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


class SmsAppointmentReportDetailView(_SmsAppointmentReportView):
    """One report: GET; PATCH a draft (findings, remarks, lines -- what is sent)."""

    required_permissions: ClassVar[list[str]] = ["sms.service_report.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"PATCH": ["sms.service_report.update"]}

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
                self,
                payload.validated_data,
                record=(AppointmentReport, pk),
            ),
        )
        return self.fresh(request, pk)


class SmsAppointmentReportItemChoicesView(SmsAPIView):
    """
    GET: the items a report line may be (`search`) -- active items, as a work
    order's lines, WITHOUT THEIR PRICES -- on `sms.service_report.view`:
    whoever writes reports may not hold the work order or item permissions.
    """

    required_permissions: ClassVar[list[str]] = ["sms.service_report.view"]

    def get(self, request: Request, org_slug: str) -> Response:
        rows = selectors.work_order_item_choices(
            search=request.query_params.get("search", "").strip(),
            fits=picker_fit(self, request),
        )
        return Response(ReportItemChoiceSerializer(rows, many=True).data)


class SmsAppointmentReportPhotoListView(_SmsAppointmentReportView):
    """POST (multipart `file`, `caption`): a photo on a draft -- `update` beside `view`."""

    required_permissions: ClassVar[list[str]] = [
        "sms.service_report.view",
        "sms.service_report.update",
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


class SmsAppointmentReportPhotoDetailView(_SmsAppointmentReportView):
    """DELETE: a photo off a draft, its file with it -- `update` beside `view`."""

    required_permissions: ClassVar[list[str]] = [
        "sms.service_report.view",
        "sms.service_report.update",
    ]

    def delete(self, request: Request, org_slug: str, pk, photo_id) -> Response:
        self.record(pk)
        services.delete_report_photo(report_id=pk, photo_id=photo_id, actor_user_id=request.user.id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SmsAppointmentReportSignView(_SmsAppointmentReportView):
    """
    POST {signer, signature, customer_name?}: sign ON THE DEVICE -- the
    technician first, then the customer, whose signature locks the report and
    completes the visit. `sign` beside `view`.
    """

    required_permissions: ClassVar[list[str]] = [
        "sms.service_report.view",
        "sms.service_report.sign",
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


class SmsAppointmentReportSignLinkView(_SmsAppointmentReportView):
    """
    POST: a NEW sign link for a customer who was not there (the old one stops
    working), valid seven days -- `sign` beside `view`. The record carries it
    (`sign_link`) for whoever may sign, while it is valid.
    """

    required_permissions: ClassVar[list[str]] = [
        "sms.service_report.view",
        "sms.service_report.sign",
    ]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        self.record(pk)
        services.issue_sign_link(report_id=pk, actor_user_id=request.user.id)
        return self.fresh(request, pk)


class SmsAppointmentReportReopenView(_SmsAppointmentReportView):
    """POST {reason}: a signed report back to a draft, its visit back in progress."""

    required_permissions: ClassVar[list[str]] = [
        "sms.service_report.view",
        "sms.service_report.reopen",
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


class SmsAppointmentReportFileView(_SmsAppointmentReportView):
    """
    GET a report's SIGNATURE or PHOTO (Q48, 2026-12-08) -- the ONLY way to see
    one. The person must hold `view` and see the report (another dealership's
    is a 404, as if it did not exist); the file must be that report's. Then
    `private_file_response()` sends it: Django in development, Nginx through
    `X-Accel-Redirect` in production. No file has an address of its own.
    """

    required_permissions: ClassVar[list[str]] = ["sms.service_report.view"]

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


class SmsAppointmentReportPdfView(_SmsAppointmentReportView):
    """
    GET the report AS A PDF (the owner, 2026-12-09) -- for View PDF (the
    preview) and Download PDF. The same checks as its files: `view`, and the
    report visible (the territory wall and the visit's people; anybody else gets
    a 404). BUILT IN MEMORY ON EACH REQUEST and never saved (the owner: "create
    pdf at the time of download, without saving any pdf in my server"); sent
    as an attachment, never cached, sandboxed if opened on its own.
    """

    required_permissions: ClassVar[list[str]] = ["sms.service_report.view"]

    def get(self, request: Request, org_slug: str, pk):
        from django.http import HttpResponse

        from core.accounts.models import User
        from products.sms.site_services.report_pdf import build_report_pdf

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


class _SmsPublicReportView(APIView):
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


class SmsPublicAppointmentReportView(_SmsPublicReportView):
    """GET: the report to sign, as the customer sees it."""

    def get(self, request: Request, org_slug: str, token) -> Response:
        def work(organization):
            record = self.report(token)
            return PublicAppointmentReportSerializer(
                record,
                context={
                    "organisation_name": organization.name,
                    "files_base": (
                        f"/api/v1/orgs/{org_slug}/sms/public/appointment-report/{token}/files"
                    ),
                },
            ).data

        return Response(self.run(org_slug, work))


class SmsPublicAppointmentReportSignView(_SmsPublicReportView):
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


class SmsPublicAppointmentReportFileView(_SmsPublicReportView):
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


class SmsOwnerChoicesView(SmsAPIView):
    """
    GET: who a Services form's OWNER picker offers (the owner, 2026-12-09) --
    the people who can see the record's territory, by name. For anybody who may make or change
    a Services record. (Scheduled Maintenance's owner has its own choices:
    somebody who can see the schedule's territory, as before.)
    """

    # Nothing required on its own: any one of the Services writes below opens it.
    required_permissions: ClassVar[list[str]] = []
    required_any_permission: ClassVar[list[str]] = [
        "sms.asset.create",
        "sms.asset.update",
        "sms.request.create",
        "sms.request.update",
        "sms.work_order.create",
        "sms.work_order.update",
        "sms.service_appointment.create",
        "sms.service_appointment.update",
        "sms.service_report.update",
        "sms.amc_plan.create",
        "sms.amc_plan.update",
        # New / Edit Customer's Owner field, in SMS (2026-12-24).
        "sms.customer.create",
        "sms.customer.update",
    ]

    def get(self, request: Request, org_slug: str) -> Response:
        # WHO MAY OWN IT (2026-12-09): people who can see the record's territory
        # -- the one it is filed at (`territory_id`: an existing record's, or its
        # parent's), else where a new one of yours would be filed. Unsure where
        # (several places, none chosen): everybody in SMS; the save checks.
        territory_id = request.query_params.get("territory_id") or None
        if territory_id is None:
            try:
                territory_id = self.home_for(WorkOrder)
            except ConflictError:
                territory_id = None
        return Response(owner_choices(self, territory_id))


class SmsCustomerListView(SmsAPIView):
    """The customers the person may see, in short (`search`), for a picker."""

    required_permissions: ClassVar[list[str]] = ["sms.customer.view"]

    def get(self, request: Request, org_slug: str) -> Response:
        search = request.query_params.get("search", "").strip()
        qs = customer_selectors.list_customers(search=search)
        return Response(CustomerSerializer(qs, many=True).data)


class SmsCustomerDirectoryView(SmsAPIView):
    """
    SMS -> Customers. GET: every customer the person may see. POST: New Customer,
    filed where the person files new records (`home_for`). THE SAME RECORDS AS
    DMS'S (one customer, two apps), on SMS's own permissions.

    NOT HOW MANY ENQUIRIES OR ORDERS (the owner, 2026-12-26): those are DMS's, and
    a customer in SMS shows its details, address and contacts.
    """

    required_permissions: ClassVar[list[str]] = ["sms.customer.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["sms.customer.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        customers = list(customer_selectors.list_customers())
        context = company_context(self.organization, customers)
        return Response(SmsCustomerSerializer(customers, many=True, context=context).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = CustomerWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        customer = customer_services.create_customer(
            territory_id=self.home_for(Customer),
            actor_user_id=request.user.id,
            **with_checked_owner(
                self,
                payload.validated_data,
                territory_id=self.home_for(Customer),
            ),
        )
        record = _customer(customer.id)
        context = company_context(self.organization, [record])
        return Response(
            SmsCustomerSerializer(record, context=context).data, status=status.HTTP_201_CREATED
        )


def _customer(customer_id) -> Customer | None:
    """One customer this person may see, or None."""
    return customer_selectors.list_customers().filter(id=customer_id).first()


def company_context(organization, companies) -> dict:
    """
    Where each company is filed, by name (2026-11-30: the list tells two
    same-named companies apart by it). Territories live in the control plane,
    so the names are looked up once here, never per row. Filtered by
    organisation: every organisation's roots share one tree table.
    """
    ids = {company.territory_id for company in companies if company and company.territory_id}
    names = dict(
        Territory.objects.filter(organization=organization, pk__in=ids).values_list("pk", "name")
    )
    return {"territory_names": names, "organisation_name": organization.name}


class SmsCustomerDetailView(SmsAPIView):
    """One customer: GET to read, PATCH to edit. No delete yet (the owner, 2026-11-26)."""

    required_permissions: ClassVar[list[str]] = ["sms.customer.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"PATCH": ["sms.customer.update"]}

    def get(self, request: Request, org_slug: str, pk) -> Response:
        record = _customer(pk)
        if not record:
            raise NotFound("Customer not found.")
        context = company_context(self.organization, [record])
        return Response(SmsCustomerSerializer(record, context=context).data)

    def patch(self, request: Request, org_slug: str, pk) -> Response:
        payload = CustomerWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        customer_services.update_customer(
            customer_id=pk,
            actor_user_id=request.user.id,
            **with_checked_owner(
                self,
                payload.validated_data,
                record=(Customer, pk),
            ),
        )
        record = _customer(pk)
        context = company_context(self.organization, [record])
        return Response(SmsCustomerSerializer(record, context=context).data)


class _SmsItemView(SmsAPIView):
    """What every Items endpoint needs: who is organisation-level, and names."""

    parser_classes: ClassVar[list] = [MultiPartParser, FormParser, JSONParser]

    def organisation_level(self, request: Request) -> bool:
        # Filing at the top of the tree is being organisation-level (the
        # owner, an organisation admin, anyone placed at the root).
        return at_the_organisation(request)

    def item_context(self, request: Request, items) -> dict:
        ids = {item.territory_id for item in items if item.territory_id}
        names = dict(
            Territory.objects.filter(organization=self.organization, pk__in=ids).values_list(
                "pk", "name"
            )
        )
        return {
            "request": request,
            "territory_names": names,
            "organisation_name": self.organization.name,
            "organisation_level": self.organisation_level(request),
        }

    def respond(self, request: Request, item_id, *, status_code=status.HTTP_200_OK) -> Response:
        item = item_selectors.get_item(item_id=item_id)
        if item is None:
            raise NotFound("Item not found.")
        context = self.item_context(request, [item])
        return Response(ItemReadSerializer(item, context=context).data, status=status_code)


class SmsItemListCreateView(_SmsItemView):
    """
    SMS -> Items: the same records as DMS's, on SMS's own permissions. GET: every
    item the person may see.
    POST: New Item -- filed at the organisation when the person is
    organisation-level (company-wide, Public: Read), else at their territory.
    """

    required_permissions: ClassVar[list[str]] = ["sms.item.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["sms.item.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        items = list(item_selectors.list_items())
        context = self.item_context(request, items)
        return Response(ItemReadSerializer(items, many=True, context=context).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = ItemWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("remove_image", None)
        item = item_services.create_item(
            territory_id=filing_place(self, request, data.pop("territory", None), what="an item"),
            actor_user_id=request.user.id,
            **data,
        )
        return self.respond(request, item.id, status_code=status.HTTP_201_CREATED)


class SmsItemDetailView(_SmsItemView):
    """One item: GET to read, PATCH to edit (`sms.item.update`). No delete."""

    required_permissions: ClassVar[list[str]] = ["sms.item.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"PATCH": ["sms.item.update"]}

    def get(self, request: Request, org_slug: str, pk) -> Response:
        return self.respond(request, pk)

    def patch(self, request: Request, org_slug: str, pk) -> Response:
        payload = ItemWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("territory", None)  # fixed once made (R3)
        item_services.update_item(
            item_id=pk,
            actor_user_id=request.user.id,
            organisation_level=self.organisation_level(request),
            **data,
        )
        return self.respond(request, pk)


class SmsItemStatusView(_SmsItemView):
    """Mark inactive / active again (`sms.item.deactivate`)."""

    required_permissions: ClassVar[list[str]] = ["sms.item.view", "sms.item.deactivate"]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        payload = ItemStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        item_services.set_item_active(
            item_id=pk,
            actor_user_id=request.user.id,
            organisation_level=self.organisation_level(request),
            active=payload.validated_data["active"],
        )
        return self.respond(request, pk)


# AMC TYPES (moved from DMS settings to SMS, the owner 2026-12-16)


class SmsAmcTypeDetailView(_SmsAmcTypeView):
    """
    One type: GET; PATCH (name, description, covers parts, active, clauses --
    what is sent); DELETE (refused while a plan is on it).
    """

    required_permissions: ClassVar[list[str]] = ["sms.amc_type.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["sms.amc_type.update"],
        "DELETE": ["sms.amc_type.delete"],
    }

    def get(self, request: Request, org_slug: str, pk) -> Response:
        return Response(_type_out(request, self.record(pk)))

    def patch(self, request: Request, org_slug: str, pk) -> Response:
        self.record(pk)
        payload = AmcTypeWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("territory_id", None)  # a type never moves
        amc_type_services.update_amc_type(type_id=pk, actor_user_id=request.user.id, **data)
        return Response(_type_out(request, self.record(pk)))

    def delete(self, request: Request, org_slug: str, pk) -> Response:
        self.record(pk)
        amc_type_services.delete_amc_type(type_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SmsAmcTypeDocumentListView(_SmsAmcTypeView):
    """
    POST (multipart: `file`, optional `title`): add a document to a type --
    changing the type, so `sms.amc_type.update` beside the page's `view` (C81).
    """

    required_permissions: ClassVar[list[str]] = ["sms.amc_type.view", "sms.amc_type.update"]
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        self.record(pk)
        payload = AmcTypeDocumentWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        amc_type_services.add_amc_type_document(
            type_id=pk, actor_user_id=request.user.id, **payload.validated_data
        )
        record = self.record(pk)
        return Response(
            _type_out(request, record),
            status=status.HTTP_201_CREATED,
        )


class SmsAmcTypeDocumentDetailView(_SmsAmcTypeView):
    """DELETE: take a document (and its file) off a type -- `update`, beside `view`."""

    required_permissions: ClassVar[list[str]] = ["sms.amc_type.view", "sms.amc_type.update"]

    def delete(self, request: Request, org_slug: str, pk, document_id) -> Response:
        self.record(pk)
        amc_type_services.delete_amc_type_document(type_id=pk, document_id=document_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SmsAmcTypeTerritoryChoicesView(SmsAPIView):
    """
    New AMC Type's Territory field (2026-12-08): the open places this person
    may file a type at, in tree order -- `{id, name, kind, depth}`, the root
    named after the organisation. On `sms.amc_type.create`: only who may make
    a type needs it.
    """

    required_permissions: ClassVar[list[str]] = ["sms.amc_type.create"]

    def get(self, request: Request, org_slug: str) -> Response:
        places = amc_type_selectors.amc_type_homes(
            organization=self.organization,
            app=self.app_code,
            allowed=None if self.membership.is_owner else frozenset({request.territory_id}),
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


class SmsContactPickerView(SmsAPIView):
    """
    The customer picker's contact persons (each with its customer), this app's
    own (2026-12-17) -- the people of every customer the person may see.
    """

    required_permissions: ClassVar[list[str]] = ["sms.customer.view"]

    def get(self, request: Request, org_slug: str) -> Response:
        search = request.query_params.get("search", "").strip()
        contacts = customer_selectors.list_contacts(search=search)
        return Response(ContactPickerSerializer(contacts, many=True).data)
