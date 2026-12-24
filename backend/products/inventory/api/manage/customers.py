"""
Inventory's own customer list (2026-12-17): the New Package form's customer picker.
"""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response

from products.dms.sales import selectors as sales_selectors
from products.dms.sales.api.serializers import CustomerSerializer
from products.inventory.api.manage.base import InventoryBaseView


class InventoryCustomerListView(InventoryBaseView):
    def get(self, request: Request, org_slug: str) -> Response:
        search = request.query_params.get("search", "").strip()
        qs = sales_selectors.list_customers(search=search)
        return Response(CustomerSerializer(qs, many=True).data)
