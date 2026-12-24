"""
HOW MUCH OF A PURCHASE ORDER HAS ARRIVED (Inventory Step 2, 2026-12-23).

Read from Inventory's goods receives (`po.goods_receives`, a reverse relation, so
this module imports nothing from Inventory). Only GOODS picked from Items can be
received: a service, or a line typed by hand, never comes into the store.

Worked out, never stored on the order: its own status stays Draft / Sent /
Cancelled. A REJECTED unit has not arrived -- its replacement is still awaited --
so pending = ordered - accepted.
"""

from __future__ import annotations

from products.dms.sales.models import ItemType

from .models import PurchaseOrder, PurchaseOrderItem, PurchaseOrderStatus

NOT_RECEIVED = "NOT_RECEIVED"
PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED"
RECEIVED = "RECEIVED"

#: What E-commerce's checkout writes on the order it files.
STORE_REFERENCE = "ECOMMERCE"


def goods_lines(po: PurchaseOrder) -> list[PurchaseOrderItem]:
    """
    The lines the store can receive. NONE on an online-store order: its checkout files
    a customer's order as a purchase order (`STORE_REFERENCE`), and receiving it would
    put stock in for something being sold. No vendor is not the sign of one: an order
    placed with our own organisation has none either.
    """
    if po.reference_no == STORE_REFERENCE:
        return []
    return [
        line
        for line in po.items.all()
        if line.product_id and line.product.item_type == ItemType.GOODS
    ]


def live_receives(po: PurchaseOrder) -> list:
    """The order's goods receives that are not void."""
    return [r for r in po.goods_receives.all() if r.status != "VOID"]


def received_by_line(po: PurchaseOrder) -> dict:
    """Order line id -> (accepted, rejected) over every live receive."""
    totals: dict = {}
    for receive in live_receives(po):
        for line in receive.lines.all():
            accepted, rejected = totals.get(line.purchase_order_item_id, (0, 0))
            totals[line.purchase_order_item_id] = (
                accepted + line.accepted,
                rejected + line.rejected,
            )
    return totals


def receive_status(po: PurchaseOrder) -> str:
    """ "" when there is nothing to receive (not sent, or no goods on it)."""
    lines = goods_lines(po)
    if po.status != PurchaseOrderStatus.SENT or not lines:
        return ""
    totals = received_by_line(po)
    accepted = sum(min(totals.get(line.id, (0, 0))[0], line.quantity) for line in lines)
    if accepted == 0:
        return NOT_RECEIVED
    ordered = sum(line.quantity for line in lines)
    return RECEIVED if accepted >= ordered else PARTIALLY_RECEIVED
