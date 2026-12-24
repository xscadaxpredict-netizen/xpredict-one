"""
E-COMMERCE'S OWN VIEWS for its Purchase Orders page and the catalog's Add item
(the owner, 2026-12-17: every app on its own views). Same rules as the other
apps -- the purchase-order and item services in DMS's modules -- behind
E-commerce's own endpoints, so E-commerce's roles will fall on them.
"""

from __future__ import annotations

from typing import ClassVar

from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from core.api import TenantAPIView
from core.organizations.models import Territory
from core.permissions.models import AppCode
from products.accounts import services as accounts_services
from products.dms.item_places import at_the_organisation, filing_place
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
from products.dms.sales import selectors as sales_selectors
from products.dms.sales import services as sales_services
from products.dms.sales.api.serializers import (
    ItemReadSerializer,
    ItemStatusSerializer,
    ItemWriteSerializer,
)
from products.ecommerce import selectors
from shared.exceptions import ConflictError
from shared.query_params import date_param


class EcommerceBaseView(TenantAPIView):
    """
    Every E-commerce endpoint that manages records (2026-12-17). Permissions
    are not built yet: views declare empty `required_permissions` /
    `method_permissions`, the slots for E-commerce's own codes. Records file in
    DMS's territory tree for now, as SMS's and Accounts' do.
    """

    app_code: str = AppCode.DMS
    required_permissions: ClassVar[list[str]] = []
    required_any_permission: ClassVar[list[str]] = []
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": [],
        "PUT": [],
        "PATCH": [],
        "DELETE": [],
    }

    def home_for(self, model):
        try:
            return super().home_for(model)
        except ConflictError:
            return Territory.objects.root_for(self.organization).id

    def territory_context(self, records) -> dict:
        ids = {r.territory_id for r in records if r and getattr(r, "territory_id", None)}
        names = dict(
            Territory.objects.filter(organization=self.organization, pk__in=ids).values_list(
                "pk", "name"
            )
        )
        return {"territory_names": names, "organisation_name": self.organization.name}


class EcommerceDashboardView(EcommerceBaseView):
    """E-commerce's Dashboard (the owner, 2026-12-24); `?from=&to=` narrow its orders."""

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(
            selectors.dashboard(
                date_from=date_param(request, "from"), date_to=date_param(request, "to")
            )
        )


class _EcommerceItemView(EcommerceBaseView):
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser, JSONParser]

    def organisation_level(self, request: Request) -> bool:
        return at_the_organisation(request)

    def item_context(self, request: Request, items) -> dict:
        return {
            "request": request,
            "organisation_level": self.organisation_level(request),
            **self.territory_context(items),
        }

    def respond(self, request: Request, item_id, *, status_code=status.HTTP_200_OK) -> Response:
        item = sales_selectors.get_item(item_id=item_id)
        if item is None:
            raise NotFound("Item not found.")
        return Response(
            ItemReadSerializer(item, context=self.item_context(request, [item])).data,
            status=status_code,
        )


class EcommerceItemListCreateView(_EcommerceItemView):
    def get(self, request: Request, org_slug: str) -> Response:
        items = list(sales_selectors.list_items())
        return Response(
            ItemReadSerializer(items, many=True, context=self.item_context(request, items)).data
        )

    def post(self, request: Request, org_slug: str) -> Response:
        payload = ItemWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("remove_image", None)
        item = sales_services.create_item(
            territory_id=filing_place(self, request, data.pop("territory", None), what="an item"),
            actor_user_id=request.user.id,
            **data,
        )
        return self.respond(request, item.id, status_code=status.HTTP_201_CREATED)


class EcommerceItemDetailView(_EcommerceItemView):
    def get(self, request: Request, org_slug: str, pk) -> Response:
        return self.respond(request, pk)

    def patch(self, request: Request, org_slug: str, pk) -> Response:
        payload = ItemWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("territory", None)  # fixed once made (R3)
        sales_services.update_item(
            item_id=pk,
            actor_user_id=request.user.id,
            organisation_level=self.organisation_level(request),
            **data,
        )
        return self.respond(request, pk)


class EcommerceItemStatusView(_EcommerceItemView):
    def post(self, request: Request, org_slug: str, pk) -> Response:
        payload = ItemStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        sales_services.set_item_active(
            item_id=pk,
            actor_user_id=request.user.id,
            organisation_level=self.organisation_level(request),
            active=payload.validated_data["active"],
        )
        return self.respond(request, pk)


class EcommercePurchaseOrderListView(EcommerceBaseView):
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


class EcommercePurchaseOrderDetailView(EcommerceBaseView):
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


class EcommercePurchaseOrderSendView(EcommerceBaseView):
    def post(self, request: Request, org_slug: str, po_id: str) -> Response:
        po = purchase_services.send_purchase_order(po_id=po_id, actor_user_id=request.user.id)
        return Response(PurchaseOrderReadSerializer(po).data)


class EcommercePurchaseOrderCancelView(EcommerceBaseView):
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


class EcommercePurchaseOrderAttachmentView(EcommerceBaseView):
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
