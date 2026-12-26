"""Inventory's reads (Step 1, 2026-12-22): stock on hand, the ledger, adjustments, reasons."""

from __future__ import annotations

import datetime
import uuid
from decimal import Decimal

from django.db.models import (
    Count,
    DecimalField,
    ExpressionWrapper,
    F,
    QuerySet,
    RowRange,
    Sum,
    Window,
)

from products.inventory.models import Package, PackageStatus
from products.inventory.packages import selectors as package_selectors
from products.shared import receiving
from products.shared.models import (
    ProductCatalog,
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderStatus,
    SalesOrderItem,
    SalesOrderStatus,
)
from products.shared.selectors import items as item_selectors
from products.shared.selectors import purchase_orders as po_selectors

from .models import (
    AdjustmentReason,
    GoodsReceive,
    GoodsReceiveLine,
    GoodsReceiveStatus,
    Shipment,
    ShipmentStatus,
    StockAdjustment,
    StockBalance,
    StockMovement,
)


def list_items() -> QuerySet[ProductCatalog]:
    """Return catalog items from the shared ProductCatalog."""
    return item_selectors.list_items()


def list_packages() -> QuerySet[Package]:
    """Return packaging slips from the shared DMS sales/logistics records."""
    return package_selectors.list_packages()


def on_hand_by_item(item_ids) -> dict[uuid.UUID, int]:
    """Stock on hand for the given items (missing = 0)."""
    return dict(
        StockBalance.objects.filter(item_id__in=list(item_ids)).values_list("item_id", "on_hand")
    )


def committed_by_item(item_ids, *, except_order_id=None) -> dict[uuid.UUID, int]:
    """
    PROMISED: on confirmed sales orders not invoiced yet (the invoice is what takes
    stock out). Counted over the whole organisation, as stock is.
    """
    lines = SalesOrderItem.all_territories.filter(
        product_id__in=list(item_ids), sales_order__status=SalesOrderStatus.CONFIRMED
    )
    if except_order_id:
        lines = lines.exclude(sales_order_id=except_order_id)
    return dict(lines.order_by().values_list("product_id").annotate(total=Sum("quantity")))


def incoming_by_item(item_ids) -> dict[uuid.UUID, int]:
    """ON ITS WAY: ordered on sent purchase orders and not accepted yet."""
    ids = list(item_ids)
    ordered = dict(
        PurchaseOrderItem.all_territories.filter(
            product_id__in=ids, purchase_order__status=PurchaseOrderStatus.SENT
        )
        # As `receiving.goods_lines`: an online-store order brings nothing in.
        .exclude(purchase_order__reference_no=receiving.STORE_REFERENCE)
        .order_by()
        .values_list("product_id")
        .annotate(total=Sum("quantity"))
    )
    accepted = dict(
        GoodsReceiveLine.all_territories.filter(
            item_id__in=ids,
            receive__status=GoodsReceiveStatus.RECEIVED,
            receive__purchase_order__status=PurchaseOrderStatus.SENT,
        )
        .order_by()
        .values_list("item_id")
        .annotate(total=Sum("accepted"))
    )
    return {item_id: max(total - accepted.get(item_id, 0), 0) for item_id, total in ordered.items()}


def stock_status(on_hand: int, reorder_point) -> str:
    if on_hand <= 0:
        return "OUT"
    if reorder_point is not None and on_hand <= int(reorder_point):
        return "LOW"
    return "IN_STOCK"


def stock_on_hand() -> list[dict]:
    """
    Stock -> Stock On Hand: every tracked item the person may see, with on hand,
    reorder level, cost price and value (= on hand x cost price; the owner, 2026-12-22).
    """
    items = list(ProductCatalog.objects.filter(track_inventory=True).order_by("name"))
    ids = [item.id for item in items]
    on_hand, committed, incoming = (
        on_hand_by_item(ids),
        committed_by_item(ids),
        incoming_by_item(ids),
    )
    rows = []
    for item in items:
        qty = on_hand.get(item.id, 0)
        cost = item.cost_price or Decimal("0")
        rows.append(
            {
                "item_id": item.id,
                "name": item.name,
                "item_code": item.item_code or "",
                "unit": item.unit,
                "is_active": item.is_active,
                "on_hand": qty,
                "committed": committed.get(item.id, 0),
                "available": qty - committed.get(item.id, 0),
                "incoming": incoming.get(item.id, 0),
                "reorder_point": int(item.reorder_point)
                if item.reorder_point is not None
                else None,
                "cost_price": cost,
                "value": cost * qty,
                "status": stock_status(qty, item.reorder_point),
            }
        )
    return rows


def item_stock(*, item: ProductCatalog, limit: int = 50) -> dict:
    """An item's Stock tab: the numbers and its latest movements, newest first."""
    qty = on_hand_by_item([item.id]).get(item.id, 0)
    committed = committed_by_item([item.id]).get(item.id, 0)
    cost = item.cost_price or Decimal("0")
    movements = list(
        StockMovement.objects.filter(item=item).order_by("-movement_date", "-created_at")[:limit]
    )
    return {
        "item_id": item.id,
        "tracked": item.track_inventory,
        "on_hand": qty,
        "committed": committed,
        "available": qty - committed,
        "incoming": incoming_by_item([item.id]).get(item.id, 0),
        "reorder_point": int(item.reorder_point) if item.reorder_point is not None else None,
        "cost_price": cost,
        "value": cost * qty,
        "status": stock_status(qty, item.reorder_point),
        "movements": movements,
    }


def stock_ledger(
    *,
    item: ProductCatalog,
    date_from: datetime.date | None = None,
    date_to: datetime.date | None = None,
) -> dict:
    """Stock -> Stock Ledger: opening balance, every movement oldest first, closing balance."""
    movements = StockMovement.objects.filter(item=item)
    opening = 0
    if date_from:
        opening = (
            movements.filter(movement_date__lt=date_from).aggregate(total=Sum("quantity"))["total"]
            or 0
        )
        movements = movements.filter(movement_date__gte=date_from)
    if date_to:
        movements = movements.filter(movement_date__lte=date_to)
    rows = []
    running = opening
    for movement in movements.order_by("movement_date", "created_at"):
        running += movement.quantity
        rows.append((movement, running))
    cost = item.cost_price or Decimal("0")
    return {
        "item_id": item.id,
        "name": item.name,
        "unit": item.unit,
        "cost_price": cost,
        "opening": opening,
        "opening_value": cost * opening,
        "rows": rows,
        "closing": running,
        "closing_value": cost * running,
    }


#: How many movements the all-items ledger shows at once; older ones by item or dates.
LEDGER_LIMIT = 500


def all_movements(
    *,
    date_from: datetime.date | None = None,
    date_to: datetime.date | None = None,
    limit: int = LEDGER_LIMIT,
) -> dict:
    """
    THE STOCK LEDGER WITH NO ITEM PICKED (the owner, 2026-12-23): every item's movements,
    newest first, each with that item's balance after it -- the same running balance its
    own ledger shows. `more` says older ones were left out.
    """
    visible = ProductCatalog.objects.filter(track_inventory=True).values("id")
    movements = StockMovement.objects.filter(item_id__in=visible)
    if date_to:
        movements = movements.filter(movement_date__lte=date_to)
    # The balance needs everything before it, so `date_from` cuts the rows afterwards
    # and not the query: newest first, what is too old is only ever the tail.
    rows = list(
        movements.annotate(
            balance=Window(
                Sum("quantity"),
                partition_by=F("item_id"),
                order_by=[F("movement_date").asc(), F("created_at").asc()],
                frame=RowRange(start=None, end=0),
            )
        )
        .select_related("item")
        .order_by("-movement_date", "-created_at")[: limit + 1]
    )
    if date_from:
        rows = [row for row in rows if row.movement_date >= date_from]
    return {"rows": rows[:limit], "more": len(rows) > limit}


def list_adjustments() -> QuerySet[StockAdjustment]:
    return (
        StockAdjustment.objects.select_related("reason")
        .annotate(
            line_count=Count("lines"),
            quantity_change=Sum("lines__quantity"),
            value_change=Sum(
                ExpressionWrapper(
                    F("lines__quantity") * F("lines__item__cost_price"),
                    output_field=DecimalField(max_digits=14, decimal_places=2),
                )
            ),
        )
        .order_by("-adjustment_date", "-created_at")
    )


def get_adjustment(*, adjustment_id) -> StockAdjustment | None:
    return (
        StockAdjustment.objects.select_related("reason")
        .prefetch_related("lines__item")
        .filter(id=adjustment_id)
        .first()
    )


def list_reasons(*, active_only: bool = False) -> QuerySet[AdjustmentReason]:
    qs = AdjustmentReason.objects.all()
    if active_only:
        qs = qs.filter(is_active=True)
    return qs.order_by("sort_order", "name")


def total_stock_value() -> Decimal:
    """THE INVENTORY ASSET today: every tracked item's stock at its cost price."""
    return sum((row["value"] for row in stock_on_hand()), Decimal("0"))


def sellable_stock(*, except_order_id=None) -> list[dict]:
    """Each tracked item's on hand and available, for the sales order and invoice forms."""
    ids = list(
        ProductCatalog.objects.filter(track_inventory=True).order_by().values_list("id", flat=True)
    )
    on_hand = on_hand_by_item(ids)
    committed = committed_by_item(ids, except_order_id=except_order_id)
    return [
        {
            "item_id": str(item_id),
            "on_hand": on_hand.get(item_id, 0),
            "available": on_hand.get(item_id, 0) - committed.get(item_id, 0),
        }
        for item_id in ids
    ]


# ---- Goods receives (Step 2, 2026-12-23) -----------------------------------------------


def receivable_orders() -> list[PurchaseOrder]:
    """Sent purchase orders with goods still to arrive, the longest waiting first."""
    orders = po_selectors.list_purchase_orders(status=PurchaseOrderStatus.SENT).order_by(
        "po_date", "created_at"
    )
    waiting = (receiving.NOT_RECEIVED, receiving.PARTIALLY_RECEIVED)
    return [po for po in orders if receiving.receive_status(po) in waiting]


def list_receives() -> QuerySet[GoodsReceive]:
    return (
        GoodsReceive.objects.select_related("purchase_order")
        .prefetch_related("lines__item", "lines__purchase_order_item", "attachments")
        .order_by("-receive_date", "-created_at")
    )


def get_receive(*, receive_id) -> GoodsReceive | None:
    return list_receives().filter(id=receive_id).first()


# ---- Shipments (Step 3, 2026-12-23) ----------------------------------------------------


def live_shipment(package: Package) -> Shipment | None:
    """The package's shipment that counts (a cancelled one does not)."""
    return next((s for s in package.shipments.all() if s.status != ShipmentStatus.CANCELLED), None)


def shippable_packages() -> QuerySet[Package]:
    """Every package that is not void, with its shipment when it has gone out."""
    return (
        package_selectors.list_packages()
        .filter(status=PackageStatus.PACKED)
        .prefetch_related("shipments")
    )


# ---- Reports (Step 4, 2026-12-23) ------------------------------------------------------


def stock_summary(
    *, date_from: datetime.date | None = None, date_to: datetime.date | None = None
) -> dict:
    """
    STOCK SUMMARY: per item, what there was, what came in, what went out and what was
    left -- and its value, which is the inventory asset as on `date_to`. Valued at the
    item's cost price, like every stock figure.
    """
    items = {i.id: i for i in ProductCatalog.objects.filter(track_inventory=True).order_by("name")}
    figures = {item_id: {"opening": 0, "in": 0, "out": 0} for item_id in items}
    movements = StockMovement.objects.filter(item_id__in=items)
    if date_to:
        movements = movements.filter(movement_date__lte=date_to)
    for item_id, day, quantity in movements.values_list("item_id", "movement_date", "quantity"):
        row = figures[item_id]
        if date_from and day < date_from:
            row["opening"] += quantity
        elif quantity > 0:
            row["in"] += quantity
        else:
            row["out"] -= quantity
    rows, total = [], Decimal("0")
    for item_id, item in items.items():
        row = figures[item_id]
        cost = item.cost_price or Decimal("0")
        closing = row["opening"] + row["in"] - row["out"]
        total += cost * closing
        rows.append(
            {
                "item_id": item_id,
                "name": item.name,
                "item_code": item.item_code or "",
                "unit": item.unit,
                "opening": row["opening"],
                "quantity_in": row["in"],
                "quantity_out": row["out"],
                "closing": closing,
                "cost_price": cost,
                "value": cost * closing,
            }
        )
    return {"total_value": total, "rows": rows}


def items_needing_stock() -> list[dict]:
    """Active tracked items that are low or out, the emptiest first."""
    rows = [r for r in stock_on_hand() if r["status"] != "IN_STOCK" and r["is_active"]]
    return sorted(rows, key=lambda r: (r["on_hand"], r["name"].lower()))


def units_to_come(po: PurchaseOrder) -> int:
    """How many units of a purchase order's goods have not arrived yet."""
    done = receiving.received_by_line(po)
    return sum(
        max(line.quantity - done.get(line.id, (0, 0))[0], 0) for line in receiving.goods_lines(po)
    )


def dashboard() -> dict:
    """INVENTORY DASHBOARD: the numbers that need somebody, and what moved last."""
    stock = stock_on_hand()
    orders = receivable_orders()
    shipments = [live_shipment(package) for package in shippable_packages()]
    return {
        "stock_value": sum((r["value"] for r in stock), Decimal("0")),
        "items_tracked": len(stock),
        "low_stock": sum(1 for r in stock if r["status"] == "LOW"),
        "out_of_stock": sum(1 for r in stock if r["status"] == "OUT"),
        "to_receive_orders": len(orders),
        "to_receive_units": sum(units_to_come(po) for po in orders),
        "to_ship": sum(1 for s in shipments if s is None),
        "in_transit": sum(1 for s in shipments if s and s.status == ShipmentStatus.SHIPPED),
        "needs_stock": items_needing_stock()[:8],
        "recent": all_movements(limit=10)["rows"],
    }
