from __future__ import annotations

import datetime
import uuid
from decimal import Decimal

from django.db.models import Count, Q, QuerySet, Sum

from core.accounts.models import User
from products.dms.purchase import receiving
from products.dms.purchase.models import PurchaseOrder, PurchaseOrderItem, PurchaseOrderStatus
from products.dms.sales.models import ItemType, ProductCatalog
from products.inventory import selectors as inventory_selectors

#: What marks an online order: checkout files it as a purchase order (for now).
ECOMMERCE_ORDER_REF = receiving.STORE_REFERENCE


def list_store_goods() -> QuerySet[ProductCatalog]:
    """Return active goods items from the single-source-of-truth ProductCatalog."""
    return ProductCatalog.objects.filter(
        item_type=ItemType.GOODS,
        is_active=True,
    ).order_by("name")


def list_my_store_orders(*, actor_user_id: uuid.UUID | None = None) -> QuerySet[PurchaseOrder]:
    """Return purchase orders raised through E-commerce checkout."""
    qs = (
        PurchaseOrder.objects.filter(reference_no=ECOMMERCE_ORDER_REF)
        .select_related("vendor", "sales_order", "delivery_customer")
        .prefetch_related("items", "history")
        .order_by("-po_date", "-created_at")
    )
    if actor_user_id is not None:
        qs = qs.filter(created_by_user_id=actor_user_id)
    return qs


ROWS = 8


def dashboard(
    *, date_from: datetime.date | None = None, date_to: datetime.date | None = None
) -> dict:
    """
    E-COMMERCE DASHBOARD (the owner, 2026-12-24): the online store's orders in the period
    -- cancelled ones counted apart, never in the value -- what sells, and the products a
    buyer cannot be served with today. Values include GST, as the buyer sees them.
    """
    placed = PurchaseOrder.objects.filter(reference_no=ECOMMERCE_ORDER_REF)
    if date_from:
        placed = placed.filter(po_date__gte=date_from)
    if date_to:
        placed = placed.filter(po_date__lte=date_to)
    cancelled = Q(status=PurchaseOrderStatus.CANCELLED)
    totals = placed.aggregate(
        orders=Count("id", filter=~cancelled),
        cancelled=Count("id", filter=cancelled),
        value=Sum("total_amount", filter=~cancelled),
    )
    value = totals["value"] or Decimal("0")
    # Past the people test: the orders were already chosen by what the person may see.
    lines = PurchaseOrderItem.all_territories.filter(
        purchase_order__in=placed.exclude(cancelled).values("id")
    )
    best = (
        lines.order_by()
        .values("product_id", "item_name")
        .annotate(quantity=Sum("quantity"), value=Sum("total_amount"))
        .order_by("-quantity", "item_name")
    )
    products = list(list_store_goods())
    stock = inventory_selectors.on_hand_by_item(p.id for p in products if p.track_inventory)
    return {
        "orders": totals["orders"],
        "cancelled": totals["cancelled"],
        "value": value,
        "average": (value / totals["orders"]).quantize(Decimal("0.01"))
        if totals["orders"]
        else Decimal("0"),
        "units": lines.aggregate(total=Sum("quantity"))["total"] or 0,
        "products": len(products),
        "best_sellers": list(best[:ROWS]),
        "recent_orders": _recent_orders(placed),
        **_products_to_fix(products, stock),
    }


def _recent_orders(placed: QuerySet[PurchaseOrder]) -> list[dict]:
    orders = list(
        placed.annotate(units=Sum("items__quantity")).order_by("-po_date", "-created_at")[:ROWS]
    )
    people = User.objects.using("default").in_bulk(
        {o.created_by_user_id for o in orders if o.created_by_user_id}
    )
    rows = []
    for order in orders:
        person = people.get(order.created_by_user_id)
        rows.append(
            {
                "id": order.id,
                "order_no": order.po_no,
                "date": order.po_date,
                "ordered_by": (
                    f"{person.first_name} {person.last_name}".strip() or person.email
                    if person
                    else ""
                ),
                "units": order.units or 0,
                "value": order.total_amount,
                "status": order.status,
            }
        )
    return rows


def _products_to_fix(products: list[ProductCatalog], stock: dict) -> dict:
    """What stops a listed product from selling: no stock, no price, or no photo."""
    rows, out_of_stock = [], 0
    for product in products:
        problems = []
        if product.track_inventory and stock.get(product.id, 0) <= 0:
            out_of_stock += 1
            problems.append("Out of stock")
        if not product.base_price:
            problems.append("No price")
        if not product.image:
            problems.append("No photo")
        if problems:
            rows.append({"id": product.id, "name": product.name, "problems": problems})
    # Out of stock first: it loses a sale today.
    rows.sort(key=lambda r: (r["problems"][0] != "Out of stock", r["name"].lower()))
    return {
        "out_of_stock": out_of_stock,
        "to_fix": len(rows),
        "products_to_fix": rows[:ROWS],
    }
