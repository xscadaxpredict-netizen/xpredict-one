from typing import ClassVar

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from core.api import TenantAPIView

from .. import selectors, services
from ..exceptions import PurchaseOrderNotFoundError, VendorNotFoundError
from ..models import PurchaseOrder, Vendor
from .serializers import (
    CancelPurchaseOrderSerializer,
    PurchaseOrderHistorySerializer,
    PurchaseOrderReadSerializer,
    PurchaseOrderWriteSerializer,
    VendorReadSerializer,
    VendorStatusSerializer,
    VendorWriteSerializer,
)


class VendorListView(TenantAPIView):
    """Purchase -> Vendors."""

    required_permissions: ClassVar[list[str]] = ["dms.order.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.order.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        status_filter = request.query_params.get("status")
        vendors = selectors.list_vendors(status=status_filter)
        return Response(VendorReadSerializer(vendors, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = VendorWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        vendor = services.create_vendor(
            territory_id=self.home_for(Vendor),
            actor_user_id=request.user.id,
            data=dict(payload.validated_data),
        )
        return Response(VendorReadSerializer(vendor).data, status=status.HTTP_201_CREATED)


class VendorDetailView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.order.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"PATCH": ["dms.order.update"]}

    def get(self, request: Request, org_slug: str, vendor_id: str) -> Response:
        vendor = selectors.get_vendor(vendor_id=vendor_id)
        if not vendor:
            raise VendorNotFoundError()
        data = VendorReadSerializer(vendor).data
        data["purchase_orders"] = selectors.vendor_purchase_orders(vendor_id=vendor.id)
        return Response(data)

    def patch(self, request: Request, org_slug: str, vendor_id: str) -> Response:
        payload = VendorWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        vendor = services.update_vendor(vendor_id=vendor_id, data=dict(payload.validated_data))
        return Response(VendorReadSerializer(vendor).data)


class VendorStatusView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.order.update"]

    def post(self, request: Request, org_slug: str, vendor_id: str) -> Response:
        payload = VendorStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        vendor = services.set_vendor_status(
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

    required_permissions: ClassVar[list[str]] = ["dms.purchase_order.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.purchase_order.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        status_filter = request.query_params.get("status")
        vendor_id = request.query_params.get("vendor_id")
        orders = selectors.list_purchase_orders(status=status_filter, vendor_id=vendor_id)
        return Response(PurchaseOrderReadSerializer(orders, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = PurchaseOrderWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        send_now = bool(data.pop("send_now", False))
        if send_now:
            # Made AND sent in one go: sending is its own permission.
            self.require_permissions("dms.purchase_order.send")
        po = services.create_purchase_order(
            territory_id=self.home_for(PurchaseOrder),
            actor_user_id=request.user.id,
            data=data,
            send_now=send_now,
        )
        return Response(PurchaseOrderReadSerializer(po).data, status=status.HTTP_201_CREATED)


class PurchaseOrderDetailView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.purchase_order.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.purchase_order.update"],
        "DELETE": ["dms.purchase_order.delete"],
    }

    def get(self, request: Request, org_slug: str, po_id: str) -> Response:
        po = selectors.get_purchase_order(po_id=po_id)
        if not po:
            raise PurchaseOrderNotFoundError()
        return Response(PurchaseOrderReadSerializer(po).data)

    def patch(self, request: Request, org_slug: str, po_id: str) -> Response:
        payload = PurchaseOrderWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("send_now", None)
        po = services.update_purchase_order(
            po_id=po_id,
            actor_user_id=request.user.id,
            data=data,
        )
        return Response(PurchaseOrderReadSerializer(po).data)

    def delete(self, request: Request, org_slug: str, po_id: str) -> Response:
        services.delete_purchase_order(po_id=po_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PurchaseOrderSendView(TenantAPIView):
    # The page's `view` beside the action (C81: a write-only view needs it).
    required_permissions: ClassVar[list[str]] = [
        "dms.purchase_order.view",
        "dms.purchase_order.send",
    ]

    def post(self, request: Request, org_slug: str, po_id: str) -> Response:
        po = services.send_purchase_order(po_id=po_id, actor_user_id=request.user.id)
        return Response(PurchaseOrderReadSerializer(po).data)


class PurchaseOrderCancelView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = [
        "dms.purchase_order.view",
        "dms.purchase_order.cancel",
    ]

    def post(self, request: Request, org_slug: str, po_id: str) -> Response:
        payload = CancelPurchaseOrderSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        po = services.cancel_purchase_order(
            po_id=po_id,
            actor_user_id=request.user.id,
            reason=payload.validated_data.get("reason", ""),
        )
        return Response(PurchaseOrderReadSerializer(po).data)


class PurchaseOrderHistoryView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.purchase_order.view"]

    def get(self, request: Request, org_slug: str, po_id: str) -> Response:
        po = selectors.get_purchase_order(po_id=po_id)
        if not po:
            raise PurchaseOrderNotFoundError()
        return Response(PurchaseOrderHistorySerializer(po.history.all(), many=True).data)
