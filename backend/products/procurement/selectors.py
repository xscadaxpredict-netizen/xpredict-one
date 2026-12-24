from __future__ import annotations

import datetime
from decimal import Decimal

from django.db.models import Avg, Count, QuerySet, Sum

from products.inventory import selectors as inventory_selectors
from products.shared import receiving
from products.shared.models import PurchaseOrder, PurchaseOrderStatus, Vendor, VendorStatus
from products.shared.selectors import purchase_orders as po_selectors
from products.shared.selectors import vendors as vendor_selectors

from .models import VendorRating


def list_purchase_orders() -> QuerySet[PurchaseOrder]:
    """Return purchase orders from the shared DMS purchase ledger."""
    return po_selectors.list_purchase_orders()


def list_vendors() -> QuerySet[Vendor]:
    """Return vendors from the shared DMS purchase directory."""
    return vendor_selectors.list_vendors()


# ---- Vendor ratings (the owner, 2026-12-19) ---------------------------------------


def vendor_ratings(vendor_id) -> QuerySet[VendorRating]:
    """A vendor's ratings, newest first, with the bill each was given from."""
    return VendorRating.objects.select_related("bill", "purchase_order").filter(vendor_id=vendor_id)


def bill_rating(bill_id) -> VendorRating | None:
    """The rating given from this bill, if any."""
    return VendorRating.objects.filter(bill_id=bill_id).first()


def rating_summary(vendor_ids=None) -> dict[str, dict]:
    """
    Each vendor's stars: `{vendor_id: {"rating": 4.25, "rating_count": 4}}` -- the
    average of its ratings' overall, and how many. Vendors with none are absent.
    """
    qs = VendorRating.objects.all()
    if vendor_ids is not None:
        qs = qs.filter(vendor_id__in=list(vendor_ids))
    rows = qs.values("vendor_id").annotate(avg=Avg("overall"), n=Count("id"))
    return {
        str(r["vendor_id"]): {"rating": round(float(r["avg"]), 2), "rating_count": r["n"]}
        for r in rows
    }


def with_ratings(vendors: list[dict]) -> list[dict]:
    """Vendor rows (serialized) with their stars added: `rating`, `rating_count`."""
    summary = rating_summary(v["id"] for v in vendors)
    for v in vendors:
        stars = summary.get(str(v["id"]), {"rating": 0, "rating_count": 0})
        v.update(stars)
    return vendors


# ---- Dashboard (the owner, 2026-12-24) --------------------------------------------

ROWS = 8


def items_to_reorder() -> list[dict]:
    """What the store is running out of, the emptiest first (Inventory's own rule)."""
    return inventory_selectors.items_needing_stock()


def dashboard(
    *,
    today: datetime.date,
    date_from: datetime.date | None = None,
    date_to: datetime.date | None = None,
) -> dict:
    """
    PROCUREMENT DASHBOARD: what is on order and late, what the store is running out of,
    and who we bought from in the period. The online store's orders are left out: they
    are filed as purchase orders but are a customer's.
    """
    orders = PurchaseOrder.objects.exclude(reference_no=receiving.STORE_REFERENCE)
    sent = orders.filter(status=PurchaseOrderStatus.SENT)
    if date_from:
        sent = sent.filter(po_date__gte=date_from)
    if date_to:
        sent = sent.filter(po_date__lte=date_to)
    ordered = sent.aggregate(orders=Count("id"), value=Sum("total_amount"))
    waiting = [
        {
            "id": po.id,
            "po_no": po.po_no,
            "vendor": po.vendor_name,
            "po_date": po.po_date,
            "expected": po.expected_delivery_date,
            "days_late": (
                max((today - po.expected_delivery_date).days, 0) if po.expected_delivery_date else 0
            ),
            "units": inventory_selectors.units_to_come(po),
        }
        for po in inventory_selectors.receivable_orders()
    ]
    waiting.sort(key=lambda row: (-row["days_late"], row["po_date"]))
    vendors = Vendor.objects.filter(status=VendorStatus.ACTIVE)
    needing = items_to_reorder()
    return {
        "waiting": len(waiting),
        "waiting_units": sum(row["units"] for row in waiting),
        "late": sum(1 for row in waiting if row["days_late"]),
        "drafts": orders.filter(status=PurchaseOrderStatus.DRAFT).count(),
        "ordered": ordered["orders"],
        "ordered_value": ordered["value"] or Decimal("0"),
        "vendors": vendors.count(),
        "to_reorder": len(needing),
        "waiting_orders": waiting[:ROWS],
        "top_vendors": _top_vendors(sent),
        "items_to_reorder": needing[:ROWS],
    }


def _top_vendors(sent: QuerySet[PurchaseOrder]) -> list[dict]:
    """Who the period's orders went to, by value, with their stars."""
    rows = list(
        sent.exclude(vendor=None)
        .order_by()
        .values("vendor_id", "vendor__name")
        .annotate(orders=Count("id"), value=Sum("total_amount"))
        .order_by("-value", "vendor__name", "vendor_id")[:ROWS]  # a tie keeps its order
    )
    stars = rating_summary(row["vendor_id"] for row in rows)
    none = {"rating": 0, "rating_count": 0}
    return [
        {
            "id": row["vendor_id"],
            "name": row["vendor__name"],
            "orders": row["orders"],
            "value": row["value"],
            **stars.get(str(row["vendor_id"]), none),
        }
        for row in rows
    ]
