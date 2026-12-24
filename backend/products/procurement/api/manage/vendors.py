"""
PROCUREMENT'S OWN VIEWS -- Suppliers -> Vendors (the owner, 2026-12-17: every app on its
own views). Permissions not built yet: empty `required_permissions` /
`method_permissions`, the slots for Procurement's own codes. The rules stay with the
module that owns the data.
"""

from __future__ import annotations

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from products.procurement.api.manage.base import ProcurementBaseView
from products.procurement.selectors import with_ratings
from products.shared.api.serializers import (
    VendorReadSerializer,
    VendorStatusSerializer,
    VendorWriteSerializer,
)
from products.shared.exceptions import VendorNotFoundError
from products.shared.models import Vendor
from products.shared.selectors import vendors as vendor_selectors
from products.shared.services import vendors as vendor_services


class ProcurementVendorListView(ProcurementBaseView):
    def get(self, request: Request, org_slug: str) -> Response:
        status_filter = request.query_params.get("status")
        vendors = vendor_selectors.list_vendors(status=status_filter)
        # With each vendor's stars (2026-12-19).
        return Response(with_ratings(list(VendorReadSerializer(vendors, many=True).data)))

    def post(self, request: Request, org_slug: str) -> Response:
        payload = VendorWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        vendor = vendor_services.create_vendor(
            territory_id=self.home_for(Vendor),
            actor_user_id=request.user.id,
            data=dict(payload.validated_data),
        )
        return Response(VendorReadSerializer(vendor).data, status=status.HTTP_201_CREATED)


class ProcurementVendorDetailView(ProcurementBaseView):
    def get(self, request: Request, org_slug: str, vendor_id: str) -> Response:
        vendor = vendor_selectors.get_vendor(vendor_id=vendor_id)
        if not vendor:
            raise VendorNotFoundError()
        data = with_ratings([dict(VendorReadSerializer(vendor).data)])[0]
        data["purchase_orders"] = vendor_selectors.vendor_purchase_orders(vendor_id=vendor.id)
        return Response(data)

    def patch(self, request: Request, org_slug: str, vendor_id: str) -> Response:
        payload = VendorWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        vendor = vendor_services.update_vendor(
            vendor_id=vendor_id, data=dict(payload.validated_data)
        )
        return Response(VendorReadSerializer(vendor).data)


class ProcurementVendorStatusView(ProcurementBaseView):
    def post(self, request: Request, org_slug: str, vendor_id: str) -> Response:
        payload = VendorStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        vendor = vendor_services.set_vendor_status(
            vendor_id=vendor_id,
            status=payload.validated_data["status"],
        )
        return Response(VendorReadSerializer(vendor).data)
