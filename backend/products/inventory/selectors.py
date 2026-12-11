from __future__ import annotations

from django.db.models import QuerySet

from products.dms.sales import selectors as sales_selectors
from products.dms.sales.models import Package, ProductCatalog


def list_items() -> QuerySet[ProductCatalog]:
    """Return catalog items from the shared ProductCatalog."""
    return sales_selectors.list_items()


def list_packages() -> QuerySet[Package]:
    """Return packaging slips from the shared DMS sales/logistics records."""
    return sales_selectors.list_packages()
