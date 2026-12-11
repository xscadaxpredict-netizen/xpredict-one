from __future__ import annotations

import uuid

from django.db.models import QuerySet

from products.dms.purchase.models import PurchaseOrder
from products.dms.sales.models import ItemType, ProductCatalog

ECOMMERCE_ORDER_REF = "ECOMMERCE"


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
