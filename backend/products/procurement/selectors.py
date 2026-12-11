from __future__ import annotations

from django.db.models import QuerySet

from products.dms.purchase import selectors as purchase_selectors
from products.dms.purchase.models import PurchaseOrder, Vendor


def list_purchase_orders() -> QuerySet[PurchaseOrder]:
    """Return purchase orders from the shared DMS purchase ledger."""
    return purchase_selectors.list_purchase_orders()


def list_vendors() -> QuerySet[Vendor]:
    """Return vendors from the shared DMS purchase directory."""
    return purchase_selectors.list_vendors()
