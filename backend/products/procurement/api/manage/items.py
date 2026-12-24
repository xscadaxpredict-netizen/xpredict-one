"""
PROCUREMENT'S OWN VIEWS -- items as a buyer needs them (the owner, 2026-12-24: every page
and button of an app stays in that app): what to reorder, and a new item added while
writing a purchase order. Somebody with no DMS and no Inventory uses both.

Permissions not built yet: empty `required_permissions` / `method_permissions`, the slots
for Procurement's own codes. The rules stay with the module that owns the data.
"""

from __future__ import annotations

from typing import ClassVar

from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from products.procurement import selectors
from products.procurement.api.manage.base import ProcurementBaseView
from products.shared.api.serializers import ItemReadSerializer, ItemWriteSerializer
from products.shared.item_places import at_the_organisation, filing_place
from products.shared.selectors import items as item_selectors
from products.shared.services import items as item_services


class ProcurementReorderItemListView(ProcurementBaseView):
    """Buying -> Items to Reorder: the list the Dashboard's tile counts."""

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(selectors.items_to_reorder())


class ProcurementItemCreateView(ProcurementBaseView):
    """The purchase-order form's "new item". Items are listed and edited elsewhere."""

    parser_classes: ClassVar[list] = [MultiPartParser, FormParser, JSONParser]

    def post(self, request: Request, org_slug: str) -> Response:
        payload = ItemWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("remove_image", None)
        created = item_services.create_item(
            territory_id=filing_place(self, request, data.pop("territory", None), what="an item"),
            actor_user_id=request.user.id,
            **data,
        )
        item = item_selectors.get_item(item_id=created.id)
        context = {
            "request": request,
            "organisation_level": at_the_organisation(request),
            **self.territory_context([item]),
        }
        return Response(
            ItemReadSerializer(item, context=context).data, status=status.HTTP_201_CREATED
        )
