"""
INVENTORY'S OWN VIEWS -- Stock (Step 1, 2026-12-22): Stock On Hand, an item's Stock tab,
the Stock Ledger, Stock Adjustments and Settings -> Adjustment reasons.
Permissions not built yet (the owner): empty slots for Inventory's own codes.
"""

from __future__ import annotations

from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from products.inventory import selectors, services
from products.inventory.api.manage.base import InventoryBaseView
from products.inventory.api.serializers import (
    AdjustmentDetailSerializer,
    AdjustmentListSerializer,
    AdjustmentWriteSerializer,
    ItemMovementSerializer,
    ItemStockSerializer,
    LedgerRowSerializer,
    ReasonSerializer,
    ReasonWriteSerializer,
    StockRowSerializer,
    VoidSerializer,
)
from products.shared.selectors import items as item_selectors
from shared.query_params import date_param


def _item_or_404(item_id):
    item = item_selectors.get_item(item_id=item_id)
    if item is None:
        raise NotFound("Item not found.")
    return item


# ---- Stock on hand, item stock, ledger -------------------------------------------------


class StockOnHandView(InventoryBaseView):
    def get(self, request: Request, org_slug: str) -> Response:
        rows = selectors.stock_on_hand()
        total = sum((row["value"] for row in rows), start=0)
        return Response(
            {"total_value": str(total), "items": StockRowSerializer(rows, many=True).data}
        )


class ItemStockView(InventoryBaseView):
    def get(self, request: Request, org_slug: str, item_id) -> Response:
        item = _item_or_404(item_id)
        return Response(ItemStockSerializer(selectors.item_stock(item=item)).data)


class StockMovementsView(InventoryBaseView):
    """The Stock Ledger before an item is picked: every item's movements, newest first."""

    def get(self, request: Request, org_slug: str) -> Response:
        found = selectors.all_movements(
            date_from=date_param(request, "from"), date_to=date_param(request, "to")
        )
        return Response(
            {
                "rows": ItemMovementSerializer(found["rows"], many=True).data,
                "more": found["more"],
            }
        )


class StockLedgerView(InventoryBaseView):
    def get(self, request: Request, org_slug: str, item_id) -> Response:
        item = _item_or_404(item_id)
        ledger = selectors.stock_ledger(
            item=item,
            date_from=date_param(request, "from"),
            date_to=date_param(request, "to"),
        )
        movements = [movement for movement, _ in ledger["rows"]]
        balances = {movement.id: balance for movement, balance in ledger["rows"]}
        return Response(
            {
                "item_id": str(ledger["item_id"]),
                "name": ledger["name"],
                "unit": ledger["unit"],
                "cost_price": str(ledger["cost_price"]),
                "opening": ledger["opening"],
                "opening_value": str(ledger["opening_value"]),
                "closing": ledger["closing"],
                "closing_value": str(ledger["closing_value"]),
                "rows": LedgerRowSerializer(
                    movements, many=True, context={"balances": balances}
                ).data,
            }
        )


# ---- Adjustments -----------------------------------------------------------------------


def _adjustment_response(adjustment_id, *, status_code=status.HTTP_200_OK) -> Response:
    adjustment = selectors.get_adjustment(adjustment_id=adjustment_id)
    if adjustment is None:
        raise NotFound("Adjustment not found.")
    return Response(AdjustmentDetailSerializer(adjustment).data, status=status_code)


class AdjustmentListCreateView(InventoryBaseView):
    def get(self, request: Request, org_slug: str) -> Response:
        return Response(AdjustmentListSerializer(selectors.list_adjustments(), many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = AdjustmentWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        adjustment = services.create_adjustment(
            reason_id=data["reason_id"],
            lines=[dict(line) for line in data["lines"]],
            adjustment_date=data.get("adjustment_date"),
            reference=data.get("reference", ""),
            notes=data.get("notes", ""),
            post=data.get("post", False),
            actor_user_id=request.user.id,
        )
        return _adjustment_response(adjustment.id, status_code=status.HTTP_201_CREATED)


class AdjustmentDetailView(InventoryBaseView):
    def get(self, request: Request, org_slug: str, adjustment_id) -> Response:
        return _adjustment_response(adjustment_id)

    def put(self, request: Request, org_slug: str, adjustment_id) -> Response:
        payload = AdjustmentWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        services.update_adjustment(
            adjustment_id=adjustment_id,
            reason_id=data["reason_id"],
            lines=[dict(line) for line in data["lines"]],
            adjustment_date=data.get("adjustment_date"),
            reference=data.get("reference", ""),
            notes=data.get("notes", ""),
            post=data.get("post", False),
            actor_user_id=request.user.id,
        )
        return _adjustment_response(adjustment_id)

    def delete(self, request: Request, org_slug: str, adjustment_id) -> Response:
        services.delete_adjustment(adjustment_id=adjustment_id, actor_user_id=request.user.id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdjustmentPostView(InventoryBaseView):
    def post(self, request: Request, org_slug: str, adjustment_id) -> Response:
        services.post_adjustment(adjustment_id=adjustment_id, actor_user_id=request.user.id)
        return _adjustment_response(adjustment_id)


class AdjustmentVoidView(InventoryBaseView):
    def post(self, request: Request, org_slug: str, adjustment_id) -> Response:
        payload = VoidSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.void_adjustment(
            adjustment_id=adjustment_id,
            reason=payload.validated_data.get("reason", ""),
            actor_user_id=request.user.id,
        )
        return _adjustment_response(adjustment_id)


# ---- Settings -> Adjustment reasons ---------------------------------------------------------


class ReasonListCreateView(InventoryBaseView):
    def get(self, request: Request, org_slug: str) -> Response:
        active_only = request.query_params.get("active") == "1"
        return Response(
            ReasonSerializer(selectors.list_reasons(active_only=active_only), many=True).data
        )

    def post(self, request: Request, org_slug: str) -> Response:
        payload = ReasonWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        reason = services.create_reason(
            name=payload.validated_data.get("name", ""),
            direction=payload.validated_data.get("direction", "BOTH"),
            actor_user_id=request.user.id,
        )
        return Response(ReasonSerializer(reason).data, status=status.HTTP_201_CREATED)


class ReasonDetailView(InventoryBaseView):
    def patch(self, request: Request, org_slug: str, reason_id) -> Response:
        payload = ReasonWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        reason = services.update_reason(
            reason_id=reason_id, actor_user_id=request.user.id, **payload.validated_data
        )
        return Response(ReasonSerializer(reason).data)
