"""
Reading items.
"""

from __future__ import annotations

import uuid

from django.db.models import Count, QuerySet

from products.shared.models import ProductCatalog


def list_products() -> QuerySet[ProductCatalog]:
    """
    The quote form's item picker: active items with Sales information switched
    on, that the person may see. A purchase-only item is never quoted.
    """
    return ProductCatalog.objects.filter(is_active=True, is_sellable=True).order_by("name")


def list_items() -> QuerySet[ProductCatalog]:
    """
    DMS -> Items: every item the person may see -- the organisation's (Public:
    Read) and their part of the tree's (`ProductCatalogManager`) -- active or
    not, with how many quote lines use each.
    """
    return (
        ProductCatalog.objects.annotate(
            quote_count=Count("quotation_items__quotation", distinct=True)
        )
        .order_by("name")
    )


def get_item(*, item_id: uuid.UUID) -> ProductCatalog | None:
    return list_items().filter(id=item_id).first()
