from __future__ import annotations

from typing import ClassVar

from rest_framework.request import Request
from rest_framework.response import Response

from core.api import TenantAPIView

from .. import selectors
from .serializers import ItemReadSerializer, PackageReadSerializer


class InventoryItemListView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        items = selectors.list_items()
        return Response(ItemReadSerializer(items, many=True).data)


class InventoryPackageListView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        packages = selectors.list_packages()
        return Response(PackageReadSerializer(packages, many=True).data)
