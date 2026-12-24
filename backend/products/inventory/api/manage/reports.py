"""
INVENTORY'S OWN VIEWS -- Home and Reports (Step 4, 2026-12-23).
Permissions not built yet (the owner): the base view's empty slots stand for
Inventory's own codes.
"""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response

from products.inventory import selectors
from products.inventory.api.manage.base import InventoryBaseView
from products.inventory.api.serializers import (
    DashboardSerializer,
    StockSummarySerializer,
)
from shared.query_params import date_param


class InventoryDashboardView(InventoryBaseView):
    def get(self, request: Request, org_slug: str) -> Response:
        return Response(DashboardSerializer(selectors.dashboard()).data)


class StockSummaryView(InventoryBaseView):
    """Opening, in, out, closing and value per item; `to` is the as-on date."""

    def get(self, request: Request, org_slug: str) -> Response:
        summary = selectors.stock_summary(
            date_from=date_param(request, "from"), date_to=date_param(request, "to")
        )
        return Response(StockSummarySerializer(summary).data)
