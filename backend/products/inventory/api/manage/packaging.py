"""
INVENTORY'S OWN VIEWS -- Logistics -> Packaging (the owner, 2026-12-17: every app on its
own views). Permissions not built yet: empty `required_permissions` /
`method_permissions`, the slots for Inventory's own codes. The rules stay with the
module that owns the data.
"""

from __future__ import annotations

from typing import ClassVar

from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from products.inventory import services
from products.inventory.api.manage.base import InventoryBaseView
from products.inventory.api.package_serializers import (
    CreatePackageSerializer,
    PackableOrderSerializer,
    PackageReadSerializer,
)
from products.inventory.packages import selectors as package_selectors
from products.inventory.packages import services as package_services
from products.shared.api.serializers import ReasonSerializer


def _get_package_or_404(package_id: str):
    package = package_selectors.get_package(package_id=package_id)
    if not package:
        raise NotFound("Package not found.")
    return package


class InventoryPackableOrdersView(InventoryBaseView):
    """Non-AMC won sales orders with remaining quantities to pack."""

    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        orders = package_selectors.list_packable_orders(
            customer_id=request.query_params.get("customer_id") or None,
        )
        return Response(PackableOrderSerializer(orders, many=True).data)


class InventoryPackageListView(InventoryBaseView):
    """Sales -> Packaging; POST creates a new package slip from a sales order."""

    required_permissions: ClassVar[list[str]] = []
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": []}

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(PackageReadSerializer(package_selectors.list_packages(), many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = CreatePackageSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        package = package_services.create_package(
            actor_user_id=request.user.id,
            **payload.validated_data,
        )
        fresh = package_selectors.get_package(package_id=package.id) or package
        return Response(PackageReadSerializer(fresh).data, status=status.HTTP_201_CREATED)


class InventoryPackageDetailView(InventoryBaseView):
    """One package slip."""

    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str, package_id: str) -> Response:
        package = _get_package_or_404(package_id)
        return Response(PackageReadSerializer(package).data)


class InventoryPackageVoidView(InventoryBaseView):
    required_permissions: ClassVar[list[str]] = []

    def post(self, request: Request, org_slug: str, package_id: str) -> Response:
        _get_package_or_404(package_id)
        payload = ReasonSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.void_package(
            package_id=package_id,
            actor_user_id=request.user.id,
            reason=payload.validated_data["reason"],
        )
        fresh = _get_package_or_404(package_id)
        return Response(PackageReadSerializer(fresh).data)
