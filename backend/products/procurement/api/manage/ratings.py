"""
PROCUREMENT'S OWN VIEWS -- vendor ratings (the owner, 2026-12-19): a vendor's
ratings on its Ratings tab, adding one with no bill, and changing one. Rating
from a bill is on the bill (Accounts' own view, the same Procurement service).
Permissions not built yet: empty slots, as every Procurement view.
"""

from __future__ import annotations

from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response

from products.dms.purchase import selectors as purchase_selectors
from products.dms.purchase.exceptions import VendorNotFoundError
from products.procurement import selectors, services
from products.procurement.api.manage.base import ProcurementBaseView
from products.procurement.models import SCORE_FIELDS


class RatingReadSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    vendor_id = serializers.UUIDField(read_only=True)
    bill_id = serializers.UUIDField(read_only=True, allow_null=True)
    bill_no = serializers.SerializerMethodField()
    purchase_order_id = serializers.UUIDField(read_only=True, allow_null=True)
    po_no = serializers.SerializerMethodField()
    quality = serializers.IntegerField(read_only=True)
    delivery = serializers.IntegerField(read_only=True)
    price = serializers.IntegerField(read_only=True)
    service = serializers.IntegerField(read_only=True)
    overall = serializers.DecimalField(max_digits=3, decimal_places=2, read_only=True)
    comment = serializers.CharField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)

    def get_bill_no(self, obj) -> str:
        return obj.bill.bill_no if obj.bill_id and obj.bill else ""

    def get_po_no(self, obj) -> str:
        return obj.purchase_order.po_no if obj.purchase_order_id and obj.purchase_order else ""


class RatingWriteSerializer(serializers.Serializer):
    quality = serializers.IntegerField(min_value=1, max_value=5)
    delivery = serializers.IntegerField(min_value=1, max_value=5)
    price = serializers.IntegerField(min_value=1, max_value=5)
    service = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(required=False, allow_blank=True, default="")


def scores_of(data: dict) -> dict:
    return {name: data[name] for name in SCORE_FIELDS}


class ProcurementVendorRatingsView(ProcurementBaseView):
    """GET a vendor's ratings; POST one with no bill."""

    def get(self, request: Request, org_slug: str, vendor_id: str) -> Response:
        if not purchase_selectors.get_vendor(vendor_id=vendor_id):
            raise VendorNotFoundError()
        return Response(RatingReadSerializer(selectors.vendor_ratings(vendor_id), many=True).data)

    def post(self, request: Request, org_slug: str, vendor_id: str) -> Response:
        if not purchase_selectors.get_vendor(vendor_id=vendor_id):
            raise VendorNotFoundError()
        payload = RatingWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        rating = services.rate_vendor(
            actor_user_id=request.user.id,
            vendor_id=vendor_id,
            scores=scores_of(payload.validated_data),
            comment=payload.validated_data["comment"],
        )
        return Response(RatingReadSerializer(rating).data, status=status.HTTP_201_CREATED)


class ProcurementRatingDetailView(ProcurementBaseView):
    """PATCH: change a rating's stars or comment."""

    def patch(self, request: Request, org_slug: str, rating_id: str) -> Response:
        payload = RatingWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        rating = services.update_rating(
            rating_id=rating_id,
            scores=scores_of(payload.validated_data),
            comment=payload.validated_data["comment"],
        )
        return Response(RatingReadSerializer(rating).data)
