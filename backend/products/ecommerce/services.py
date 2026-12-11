from __future__ import annotations

import uuid

from config.transactions import tenant_atomic
from products.dms.purchase.models import PurchaseOrder
from products.dms.purchase.services import create_purchase_order
from products.dms.sales.models import ItemType, ProductCatalog

from .exceptions import EmptyCartError, StoreProductNotFoundError
from .selectors import ECOMMERCE_ORDER_REF


@tenant_atomic
def place_store_order(
    *,
    territory_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    items: list[dict],
    notes: str = "",
) -> PurchaseOrder:
    """
    Validate cart items against ProductCatalog (single source of truth) and
    raise a PurchaseOrder via dms_purchase.services.create_purchase_order.
    """
    if not items:
        raise EmptyCartError()

    product_ids = [item["product_id"] for item in items]
    catalog = {
        str(p.pk): p
        for p in ProductCatalog.objects.filter(
            pk__in=product_ids,
            item_type=ItemType.GOODS,
            is_active=True,
        )
    }

    lines: list[dict] = []
    for entry in items:
        pid = str(entry["product_id"])
        product = catalog.get(pid)
        if product is None:
            raise StoreProductNotFoundError()
        lines.append(
            {
                "product_id": product.pk,
                "item_name": product.name,
                "description": product.sales_description or "",
                "hsn_code": product.hsn_code or "",
                "unit": product.unit or "nos",
                "quantity": int(entry["quantity"]),
                "rate": product.base_price,
                "discount_pct": 0,
                "gst_rate": product.gst_rate,
            }
        )

    return create_purchase_order(
        territory_id=territory_id,
        actor_user_id=actor_user_id,
        data={
            "reference_no": ECOMMERCE_ORDER_REF,
            "notes": notes.strip(),
            "items": lines,
        },
        send_now=True,
    )
