from __future__ import annotations

from typing import ClassVar

from rest_framework.request import Request
from rest_framework.response import Response

from core.api import TenantAPIView

from .. import selectors
from .serializers import PurchaseOrderReadSerializer, VendorReadSerializer


class ProcurementPurchaseOrderListView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        orders = selectors.list_purchase_orders()
        return Response(PurchaseOrderReadSerializer(orders, many=True).data)


class ProcurementVendorListView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        vendors = selectors.list_vendors()
        return Response(VendorReadSerializer(vendors, many=True).data)
