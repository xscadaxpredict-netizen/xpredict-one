"""
PROCUREMENT'S OWN VIEWS -- Buying -> Purchase Orders (the owner, 2026-12-17: every app
on its own views). Permissions not built yet: empty `required_permissions` /
`method_permissions`, the slots for Procurement's own codes. The rules stay with the
module that owns the data.
"""

from __future__ import annotations

from typing import ClassVar

from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from products.accounts import services as accounts_services
from products.dms.owners import territory_of, with_checked_owner
from products.dms.purchase import selectors as purchase_selectors
from products.dms.purchase import services as purchase_services
from products.dms.purchase.api.serializers import (
    CancelPurchaseOrderSerializer,
    PurchaseOrderReadSerializer,
    PurchaseOrderWriteSerializer,
)
from products.dms.purchase.api.uploads import body_and_files
from products.dms.purchase.exceptions import PurchaseOrderNotFoundError
from products.dms.purchase.models import PurchaseOrder
from products.procurement.api.manage.base import ProcurementBaseView


class ProcurementPurchaseOrderListView(ProcurementBaseView):
    parser_classes: ClassVar[list] = [JSONParser, MultiPartParser, FormParser]

    def get(self, request: Request, org_slug: str) -> Response:
        orders = list(
            purchase_selectors.list_purchase_orders(
                status=request.query_params.get("status"),
                vendor_id=request.query_params.get("vendor_id"),
            )
        )
        return Response(PurchaseOrderReadSerializer(orders, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        body, files, _ = body_and_files(request)
        payload = PurchaseOrderWriteSerializer(data=body)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        send_now = bool(data.pop("send_now", False))
        territory_id = self.home_for(PurchaseOrder)
        po = purchase_services.create_purchase_order(
            territory_id=territory_id,
            actor_user_id=request.user.id,
            data=with_checked_owner(self.organization, data, territory_id=territory_id),
            send_now=send_now,
            files=files,
        )
        return Response(PurchaseOrderReadSerializer(po).data, status=status.HTTP_201_CREATED)


class ProcurementPurchaseOrderDetailView(ProcurementBaseView):
    parser_classes: ClassVar[list] = [JSONParser, MultiPartParser, FormParser]

    def get(self, request: Request, org_slug: str, po_id: str) -> Response:
        po = purchase_selectors.get_purchase_order(po_id=po_id)
        if not po:
            raise PurchaseOrderNotFoundError()
        return Response(PurchaseOrderReadSerializer(po).data)

    def patch(self, request: Request, org_slug: str, po_id: str) -> Response:
        body, files, remove = body_and_files(request)
        payload = PurchaseOrderWriteSerializer(data=body, partial=True)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("send_now", None)
        po = purchase_services.update_purchase_order(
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
        purchase_services.delete_purchase_order(po_id=po_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProcurementPurchaseOrderSendView(ProcurementBaseView):
    def post(self, request: Request, org_slug: str, po_id: str) -> Response:
        po = purchase_services.send_purchase_order(po_id=po_id, actor_user_id=request.user.id)
        return Response(PurchaseOrderReadSerializer(po).data)


class ProcurementPurchaseOrderCancelView(ProcurementBaseView):
    def post(self, request: Request, org_slug: str, po_id: str) -> Response:
        payload = CancelPurchaseOrderSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        # Accounts' guarded cancel: an order that has a bill is not cancelled.
        po = accounts_services.cancel_purchase_order(
            po_id=po_id,
            actor_user_id=request.user.id,
            reason=payload.validated_data.get("reason", ""),
        )
        return Response(PurchaseOrderReadSerializer(po).data)


class ProcurementPurchaseOrderAttachmentView(ProcurementBaseView):
    """POST files (`attachments`): kept on the order -- the PO hard copy, a signed scan."""

    parser_classes: ClassVar[list] = [MultiPartParser, FormParser]

    def post(self, request: Request, org_slug: str, po_id: str) -> Response:
        if not purchase_selectors.get_purchase_order(po_id=po_id):  # in reach, or 404
            raise PurchaseOrderNotFoundError()
        po = purchase_services.add_purchase_order_attachments(
            po_id=po_id,
            files=request.FILES.getlist("attachments"),
            actor_user_id=request.user.id,
        )
        return Response(PurchaseOrderReadSerializer(po).data)
