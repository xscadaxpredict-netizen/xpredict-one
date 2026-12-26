"""
Inventory's own customer list (2026-12-17): the New Package form's customer picker.
"""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response

from products.inventory.api.manage.base import InventoryBaseView
from products.shared.api.serializers import CustomerSerializer
from products.shared.selectors import customers as customer_selectors


class InventoryCustomerListView(InventoryBaseView):
    def get(self, request: Request, org_slug: str) -> Response:
        search = request.query_params.get("search", "").strip()
        qs = customer_selectors.list_customers(search=search)
        return Response(CustomerSerializer(qs, many=True).data)
