from __future__ import annotations

from typing import ClassVar

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from core.api import TenantAPIView
from products.dms.purchase.api.serializers import PurchaseOrderReadSerializer
from products.dms.purchase.models import PurchaseOrder
from products.dms.sales.api.serializers import ItemReadSerializer

from .. import selectors, services
from .serializers import StoreCheckoutSerializer


class StoreCatalogView(TenantAPIView):
    """List active goods items from ProductCatalog for Store Catalog."""

    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        items = list(selectors.list_store_goods())
        serializer = ItemReadSerializer(items, many=True)
        return Response(serializer.data)


class StoreCheckoutView(TenantAPIView):
    """Place an E-commerce cart order and raise a PurchaseOrder."""

    required_permissions: ClassVar[list[str]] = []

    def post(self, request: Request, org_slug: str) -> Response:
        payload = StoreCheckoutSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        po = services.place_store_order(
            territory_id=self.home_for(PurchaseOrder),
            actor_user_id=request.user.id,
            items=data["items"],
            notes=data.get("notes", ""),
        )
        return Response(PurchaseOrderReadSerializer(po).data, status=status.HTTP_201_CREATED)


class MyOrdersView(TenantAPIView):
    """List purchase orders placed by the current user through E-commerce."""

    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        orders = selectors.list_my_store_orders(actor_user_id=request.user.id)
        return Response(PurchaseOrderReadSerializer(orders, many=True).data)
