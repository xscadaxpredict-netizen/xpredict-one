"""Read-only queries for DMS Purchase (Vendors & Purchase Orders)."""

from __future__ import annotations

import uuid
from typing import Any

from django.db.models import QuerySet

from .models import PurchaseOrder, Vendor


def list_vendors(
    *,
    status: str | None = None,
    territory_id: uuid.UUID | None = None,
) -> QuerySet[Vendor]:
    qs = Vendor.objects.prefetch_related("contacts").order_by("name", "-created_at")
    if territory_id is not None:
        qs = qs.filter(territory_id=territory_id)
    if status:
        qs = qs.filter(status=status)
    return qs


def get_vendor(*, vendor_id: uuid.UUID | str) -> Vendor | None:
    return Vendor.objects.prefetch_related("contacts").filter(pk=vendor_id).first()


def list_purchase_orders(
    *,
    status: str | None = None,
    vendor_id: uuid.UUID | str | None = None,
    territory_id: uuid.UUID | None = None,
) -> QuerySet[PurchaseOrder]:
    qs = (
        PurchaseOrder.objects.select_related("vendor", "sales_order", "delivery_customer")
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
        PurchaseOrder.objects.select_related("vendor", "sales_order", "delivery_customer")
        .prefetch_related("items__product", "history", "goods_receives__lines")
        .filter(pk=po_id)
        .first()
    )


def vendor_purchase_orders(*, vendor_id: uuid.UUID | str) -> list[dict[str, Any]]:
    rows = (
        PurchaseOrder.objects.filter(vendor_id=vendor_id)
        .order_by("-po_date", "-created_at")
        .values("id", "po_no", "po_date", "expected_delivery_date", "status", "total_amount")
    )
    return list(rows)
