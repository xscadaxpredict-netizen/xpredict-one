"""
Reading purchase orders: those the open app shows (`products/shared/source.py`).
"""

from __future__ import annotations

import uuid

from django.db.models import QuerySet

from products.shared.models import PurchaseOrder
from products.shared.source import seen_here_q


def list_purchase_orders(
    *,
    status: str | None = None,
    vendor_id: uuid.UUID | str | None = None,
    territory_id: uuid.UUID | None = None,
) -> QuerySet[PurchaseOrder]:
    qs = (
        PurchaseOrder.objects.filter(seen_here_q(PurchaseOrder))
        .select_related("vendor", "sales_order", "delivery_customer")
        .prefetch_related("items__product", "history", "goods_receives__lines")
        .order_by("-po_date", "-created_at")
    )
    if territory_id is not None:
        qs = qs.filter(territory_id=territory_id)
    if status:
        qs = qs.filter(status=status)
    if vendor_id:
        qs = qs.filter(vendor_id=vendor_id)
    return qs


def get_purchase_order(*, po_id: uuid.UUID | str) -> PurchaseOrder | None:
    return (
        PurchaseOrder.objects.filter(seen_here_q(PurchaseOrder))
        .select_related("vendor", "sales_order", "delivery_customer")
        .prefetch_related("items__product", "history", "goods_receives__lines")
        .filter(pk=po_id)
        .first()
    )
