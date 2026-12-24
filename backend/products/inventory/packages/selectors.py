"""
Reading packages, and what of an order is still to pack.
"""

from __future__ import annotations

import uuid

from django.db.models import Q, QuerySet

from products.inventory.models import Package, PackageItem, PackageStatus
from products.shared.models import WON_ORDER_STATUSES, QuoteType, SalesOrder
from products.shared.selectors.sales_orders import list_sales_orders, visible_orders_q


def list_packages() -> QuerySet[Package]:
    """Sales -> Packaging, newest first: visible when its sales order is."""
    return (
        Package.objects.filter(
            sales_order_id__in=SalesOrder.objects.filter(visible_orders_q()).values("id")
        )
        .select_related("sales_order", "customer")
        .prefetch_related("items__order_item")
        .order_by("-package_date", "-created_at")
    )


def get_package(*, package_id: uuid.UUID | str) -> Package | None:
    """One package of `list_packages()`; None when out of reach (the view 404s)."""
    return list_packages().filter(pk=package_id).first()


def packed_quantities_for_order(order_id: uuid.UUID | str) -> dict[uuid.UUID, int]:
    """Return {order_item_id: total_packed_qty} across non-void packages for `order_id`."""
    totals: dict[uuid.UUID, int] = {}
    rows = PackageItem.all_territories.filter(
        package__sales_order_id=order_id,
        package__status=PackageStatus.PACKED,
    ).values_list("order_item_id", "quantity")
    for item_id, qty in rows:
        totals[item_id] = totals.get(item_id, 0) + qty
    return totals


def packing_status_for_order(order: SalesOrder) -> str:
    """Computed packing summary: NOT_APPLICABLE / NOT_PACKED / PARTIALLY_PACKED / PACKED."""
    if order.order_type == QuoteType.AMC or order.status not in WON_ORDER_STATUSES:
        return "NOT_APPLICABLE"
    items = list(order.items.all())
    if not items:
        return "NOT_APPLICABLE"
    packed = packed_quantities_for_order(order.id)
    total_packed = sum(packed.values())
    if total_packed <= 0:
        return "NOT_PACKED"
    if all(packed.get(item.id, 0) >= item.quantity for item in items):
        return "PACKED"
    return "PARTIALLY_PACKED"


def list_packable_orders(*, customer_id: uuid.UUID | str | None = None) -> list[SalesOrder]:
    """Non-AMC won sales orders that still have remaining quantity to pack."""
    qs = (
        list_sales_orders()
        .filter(status__in=WON_ORDER_STATUSES)
        .exclude(order_type=QuoteType.AMC)
    )
    if customer_id:
        qs = qs.filter(Q(customer_id=customer_id) | Q(enquiry__customer_id=customer_id))
    result: list[SalesOrder] = []
    for order in qs:
        packed = packed_quantities_for_order(order.id)
        if any(item.quantity - packed.get(item.id, 0) > 0 for item in order.items.all()):
            result.append(order)
    return result
