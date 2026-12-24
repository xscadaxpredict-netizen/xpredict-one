"""
INVENTORY'S OWN VIEWS -- Logistics -> Shipments & Delivery (Step 3, 2026-12-23).
Permissions not built yet (the owner): the base view's empty slots stand for
Inventory's own codes.
"""

from __future__ import annotations

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from products.inventory import selectors, services
from products.inventory.api.manage.base import InventoryBaseView
from products.inventory.api.serializers import (
    DeliverWriteSerializer,
    ShipmentSerializer,
    ShippablePackageSerializer,
    ShipWriteSerializer,
    TransportWriteSerializer,
)


class ShipmentListView(InventoryBaseView):
    """Every package that is not void, with its shipment when it has gone out."""

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(ShippablePackageSerializer(selectors.shippable_packages(), many=True).data)


class ShipPackageView(InventoryBaseView):
    def post(self, request: Request, org_slug: str, package_id) -> Response:
        payload = ShipWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        shipment = services.ship_package(
            package_id=package_id, actor_user_id=request.user.id, **payload.validated_data
        )
        return Response(ShipmentSerializer(shipment).data, status=status.HTTP_201_CREATED)


class ShipmentDeliverView(InventoryBaseView):
    def post(self, request: Request, org_slug: str, shipment_id) -> Response:
        payload = DeliverWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        shipment = services.deliver_shipment(
            shipment_id=shipment_id, actor_user_id=request.user.id, **payload.validated_data
        )
        return Response(ShipmentSerializer(shipment).data)


class ShipmentDetailView(InventoryBaseView):
    """PATCH: transport details, while on the road. DELETE: cancel (its challan is kept)."""

    def patch(self, request: Request, org_slug: str, shipment_id) -> Response:
        payload = TransportWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        shipment = services.update_transport(
            shipment_id=shipment_id, actor_user_id=request.user.id, **payload.validated_data
        )
        return Response(ShipmentSerializer(shipment).data)

    def delete(self, request: Request, org_slug: str, shipment_id) -> Response:
        services.cancel_shipment(shipment_id=shipment_id, actor_user_id=request.user.id)
        return Response(status=status.HTTP_204_NO_CONTENT)
