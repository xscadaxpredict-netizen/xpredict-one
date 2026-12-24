"""
INVENTORY'S OWN VIEWS -- Catalog -> Items (the owner, 2026-12-17: every app on its own
views). Since 2026-12-22 they take Track inventory and its opening stock, and show real
stock. Permissions not built yet: empty `required_permissions` / `method_permissions`,
the slots for Inventory's own codes. The rules stay with the module that owns the data.
"""

from __future__ import annotations

from typing import ClassVar

from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from products.inventory import selectors, services
from products.inventory.api.manage.base import InventoryBaseView
from products.inventory.api.serializers import (
    InventoryItemReadSerializer,
    InventoryItemWriteSerializer,
)
from products.shared.api.serializers import ItemStatusSerializer
from products.shared.item_places import at_the_organisation, filing_place
from products.shared.selectors import items as item_selectors


class _InventoryItemView(InventoryBaseView):
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser, JSONParser]

    def organisation_level(self, request: Request) -> bool:
        return at_the_organisation(request)

    def item_context(self, request: Request, items) -> dict:
        tracked = [i.id for i in items if i.track_inventory]
        return {
            "request": request,
            "organisation_level": self.organisation_level(request),
            "on_hand": selectors.on_hand_by_item(tracked),
            "committed": selectors.committed_by_item(tracked),
            **self.territory_context(items),
        }

    def respond(self, request: Request, item_id, *, status_code=status.HTTP_200_OK) -> Response:
        item = item_selectors.get_item(item_id=item_id)
        if item is None:
            raise NotFound("Item not found.")
        return Response(
            InventoryItemReadSerializer(item, context=self.item_context(request, [item])).data,
            status=status_code,
        )


class InventoryItemListCreateView(_InventoryItemView):
    def get(self, request: Request, org_slug: str) -> Response:
        items = list(item_selectors.list_items())
        return Response(
            InventoryItemReadSerializer(
                items, many=True, context=self.item_context(request, items)
            ).data
        )

    def post(self, request: Request, org_slug: str) -> Response:
        payload = InventoryItemWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("remove_image", None)
        item = services.create_item(
            territory_id=filing_place(self, request, data.pop("territory", None), what="an item"),
            actor_user_id=request.user.id,
            **data,
        )
        return self.respond(request, item.id, status_code=status.HTTP_201_CREATED)


class InventoryItemDetailView(_InventoryItemView):
    def get(self, request: Request, org_slug: str, pk) -> Response:
        return self.respond(request, pk)

    def patch(self, request: Request, org_slug: str, pk) -> Response:
        payload = InventoryItemWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("territory", None)  # fixed once made (R3)
        services.update_item(
            item_id=pk,
            actor_user_id=request.user.id,
            organisation_level=self.organisation_level(request),
            **data,
        )
        return self.respond(request, pk)


class InventoryItemStatusView(_InventoryItemView):
    def post(self, request: Request, org_slug: str, pk) -> Response:
        payload = ItemStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.set_item_active(
            item_id=pk,
            actor_user_id=request.user.id,
            organisation_level=self.organisation_level(request),
            active=payload.validated_data["active"],
        )
        return self.respond(request, pk)
