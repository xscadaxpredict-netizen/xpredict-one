"""
INVENTORY'S OWN VIEWS -- Inbound -> Purchase Receives (Step 2, 2026-12-23).
Permissions not built yet (the owner): the base view's empty slots stand for
Inventory's own codes.
"""

from __future__ import annotations

from typing import ClassVar

from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from products.dms.purchase.api.uploads import body_and_files
from products.inventory import selectors, services
from products.inventory.api.manage.base import InventoryBaseView
from products.inventory.api.serializers import (
    GoodsReceiveSerializer,
    ReceivableOrderSerializer,
    ReceiveWriteSerializer,
    VoidSerializer,
)


def _respond(receive_id, *, status_code=status.HTTP_200_OK) -> Response:
    receive = selectors.get_receive(receive_id=receive_id)
    if receive is None:
        raise NotFound("Goods receive not found.")
    return Response(GoodsReceiveSerializer(receive).data, status=status_code)


class ReceivableOrderListView(InventoryBaseView):
    """Pending to receive: sent purchase orders with goods still to arrive."""

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(ReceivableOrderSerializer(selectors.receivable_orders(), many=True).data)


class ReceiveListCreateView(InventoryBaseView):
    parser_classes: ClassVar[list] = [JSONParser, MultiPartParser, FormParser]

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(GoodsReceiveSerializer(selectors.list_receives(), many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        body, files, _ = body_and_files(request)
        payload = ReceiveWriteSerializer(data=body)
        payload.is_valid(raise_exception=True)
        receive = services.receive_goods(
            actor_user_id=request.user.id, files=files, **payload.validated_data
        )
        return _respond(receive.id, status_code=status.HTTP_201_CREATED)


class ReceiveDetailView(InventoryBaseView):
    def get(self, request: Request, org_slug: str, receive_id) -> Response:
        return _respond(receive_id)


class ReceiveVoidView(InventoryBaseView):
    def post(self, request: Request, org_slug: str, receive_id) -> Response:
        payload = VoidSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.void_goods_receive(
            receive_id=receive_id,
            reason=payload.validated_data.get("reason", ""),
            actor_user_id=request.user.id,
        )
        return _respond(receive_id)
