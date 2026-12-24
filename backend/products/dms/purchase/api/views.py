from typing import ClassVar

from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from core.api import TenantAPIView
from products.shared.api.serializers import (
    CancelPurchaseOrderSerializer,
    PurchaseOrderHistorySerializer,
    PurchaseOrderReadSerializer,
    PurchaseOrderWriteSerializer,
    VendorReadSerializer,
    VendorStatusSerializer,
    VendorWriteSerializer,
)
from products.shared.api.uploads import body_and_files
from products.shared.exceptions import PurchaseOrderNotFoundError, VendorNotFoundError
from products.shared.models import PurchaseOrder, Vendor
from products.shared.owners import owner_choices, territory_of, with_checked_owner
from products.shared.selectors import purchase_orders as po_selectors
from products.shared.selectors import vendors as vendor_selectors
from products.shared.services import purchase_orders as po_services
from products.shared.services import vendors as vendor_services
from shared.exceptions import ConflictError


class VendorListView(TenantAPIView):
    """Purchase -> Vendors."""

    required_permissions: ClassVar[list[str]] = ["dms.order.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.order.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        status_filter = request.query_params.get("status")
        vendors = vendor_selectors.list_vendors(status=status_filter)
        return Response(VendorReadSerializer(vendors, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = VendorWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        vendor = vendor_services.create_vendor(
            territory_id=self.home_for(Vendor),
            actor_user_id=request.user.id,
            data=dict(payload.validated_data),
        )
        return Response(VendorReadSerializer(vendor).data, status=status.HTTP_201_CREATED)


class VendorDetailView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.order.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"PATCH": ["dms.order.update"]}

    def get(self, request: Request, org_slug: str, vendor_id: str) -> Response:
        vendor = vendor_selectors.get_vendor(vendor_id=vendor_id)
        if not vendor:
            raise VendorNotFoundError()
        data = VendorReadSerializer(vendor).data
        data["purchase_orders"] = vendor_selectors.vendor_purchase_orders(vendor_id=vendor.id)
        return Response(data)

    def patch(self, request: Request, org_slug: str, vendor_id: str) -> Response:
        payload = VendorWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        vendor = vendor_services.update_vendor(
            vendor_id=vendor_id, data=dict(payload.validated_data)
        )
        return Response(VendorReadSerializer(vendor).data)


class VendorStatusView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.order.update"]

    def post(self, request: Request, org_slug: str, vendor_id: str) -> Response:
        payload = VendorStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        vendor = vendor_services.set_vendor_status(
            vendor_id=vendor_id,
            status=payload.validated_data["status"],
        )
        return Response(VendorReadSerializer(vendor).data)


class PurchaseOrderListView(TenantAPIView):
    """
    Purchase -> Purchase Orders. ITS OWN PERMISSIONS since `permissions/0044`
    (2026-12-11): `dms.purchase_order.*`, owner only at first -- it borrowed
    Sales Orders' `dms.order.*` before.
    """

    parser_classes: ClassVar[list] = [JSONParser, MultiPartParser, FormParser]

    required_permissions: ClassVar[list[str]] = ["dms.purchase_order.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.purchase_order.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        status_filter = request.query_params.get("status")
        vendor_id = request.query_params.get("vendor_id")
        orders = po_selectors.list_purchase_orders(status=status_filter, vendor_id=vendor_id)
        return Response(PurchaseOrderReadSerializer(orders, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        body, files, _ = body_and_files(request)
        payload = PurchaseOrderWriteSerializer(data=body)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        send_now = bool(data.pop("send_now", False))
        if send_now:
            # Made AND sent in one go: sending is its own permission.
            self.require_permissions("dms.purchase_order.send")
        territory_id = self.home_for(PurchaseOrder)
        po = po_services.create_purchase_order(
            territory_id=territory_id,
            actor_user_id=request.user.id,
            # Its owner (2b-2b): somebody who can see where it is filed.
            data=with_checked_owner(self.organization, data, territory_id=territory_id),
            send_now=send_now,
            files=files,
        )
        return Response(PurchaseOrderReadSerializer(po).data, status=status.HTTP_201_CREATED)


class PurchaseOrderDetailView(TenantAPIView):
    parser_classes: ClassVar[list] = [JSONParser, MultiPartParser, FormParser]

    required_permissions: ClassVar[list[str]] = ["dms.purchase_order.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.purchase_order.update"],
        "DELETE": ["dms.purchase_order.delete"],
    }

    def get(self, request: Request, org_slug: str, po_id: str) -> Response:
        po = po_selectors.get_purchase_order(po_id=po_id)
        if not po:
            raise PurchaseOrderNotFoundError()
        return Response(PurchaseOrderReadSerializer(po).data)

    def patch(self, request: Request, org_slug: str, po_id: str) -> Response:
        body, files, remove = body_and_files(request)
        payload = PurchaseOrderWriteSerializer(data=body, partial=True)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("send_now", None)
        po = po_services.update_purchase_order(
            po_id=po_id,
            actor_user_id=request.user.id,
            data=with_checked_owner(
                self.organization, data, territory_id=territory_of(PurchaseOrder, po_id)
            ),
            files=files,
            remove_attachment_ids=remove,
        )
        return Response(PurchaseOrderReadSerializer(po).data)

    def delete(self, request: Request, org_slug: str, po_id: str) -> Response:
        po_services.delete_purchase_order(po_id=po_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PurchaseOrderSendView(TenantAPIView):
    # The page's `view` beside the action (C81: a write-only view needs it).
    required_permissions: ClassVar[list[str]] = [
        "dms.purchase_order.view",
        "dms.purchase_order.send",
    ]

    def post(self, request: Request, org_slug: str, po_id: str) -> Response:
        po = po_services.send_purchase_order(po_id=po_id, actor_user_id=request.user.id)
        return Response(PurchaseOrderReadSerializer(po).data)


class PurchaseOrderCancelView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = [
        "dms.purchase_order.view",
        "dms.purchase_order.cancel",
    ]

    def post(self, request: Request, org_slug: str, po_id: str) -> Response:
        payload = CancelPurchaseOrderSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        po = po_services.cancel_purchase_order(
            po_id=po_id,
            actor_user_id=request.user.id,
            reason=payload.validated_data.get("reason", ""),
        )
        return Response(PurchaseOrderReadSerializer(po).data)


class PurchaseOrderHistoryView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.purchase_order.view"]

    def get(self, request: Request, org_slug: str, po_id: str) -> Response:
        po = po_selectors.get_purchase_order(po_id=po_id)
        if not po:
            raise PurchaseOrderNotFoundError()
        return Response(PurchaseOrderHistorySerializer(po.history.all(), many=True).data)


class PurchaseOwnerChoicesView(TenantAPIView):
    """
    GET: who the purchase order form's OWNER picker offers (2b-2b) -- the people
    who can see the order's territory (`?territory_id=`), else where a new one of
    the caller's would be filed. Opened by making or editing purchase orders.
    """

    # Nothing required on its own: either write below opens it.
    required_permissions: ClassVar[list[str]] = []
    required_any_permission: ClassVar[list[str]] = [
        "dms.purchase_order.create",
        "dms.purchase_order.update",
    ]

    def get(self, request: Request, org_slug: str) -> Response:
        territory_id = request.query_params.get("territory_id") or None
        if territory_id is None:
            try:
                territory_id = self.home_for(PurchaseOrder)
            except ConflictError:
                territory_id = None
        return Response(owner_choices(self.organization, territory_id))


class PurchaseOrderAttachmentView(TenantAPIView):
    """POST files (`attachments`): kept on the order -- the PO hard copy, a signed scan."""

    required_permissions: ClassVar[list[str]] = ["dms.purchase_order.update"]
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser]

    def post(self, request: Request, org_slug: str, po_id: str) -> Response:
        if not po_selectors.get_purchase_order(po_id=po_id):  # in reach, or 404
            raise PurchaseOrderNotFoundError()
        po = po_services.add_purchase_order_attachments(
            po_id=po_id,
            files=request.FILES.getlist("attachments"),
            actor_user_id=request.user.id,
        )
        return Response(PurchaseOrderReadSerializer(po).data)
