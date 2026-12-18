"""
WHERE AN ITEM MAY BE PICKED (R3, the owner 2026-12-18), for the item pickers of
every DMS module -- Sales (quote, sales order, invoice, purchase order) and
Services (asset, work order, scheduled maintenance, service report).

A picker given `?territory=<id>` -- the territory of the record being edited --
offers only the items that fit it (`items_fitting_q()`); without one, the
items the person may see (`ProductCatalogManager`). The record's save checks it
again (`assert_lines_fit()`).
"""

from __future__ import annotations

import uuid

from django.db.models import Q
from rest_framework.exceptions import NotFound

from core.organizations.models import Territory
from core.organizations.selectors import apps_running_at
from core.permissions.models import AppCode
from products.dms.sales.models import items_fitting_q
from shared.base_models import ItemPlace, item_place


def item_root():
    """The organisation's root, as this request decided it (`item_place`)."""
    place = item_place.get()
    return place.root_id if isinstance(place, ItemPlace) else None


def dms_territory(organization, territory_id) -> uuid.UUID:
    """A territory of this organisation that runs DMS -- 404 otherwise."""
    try:
        wanted = uuid.UUID(str(territory_id))
    except ValueError:
        raise NotFound("Territory not found.") from None
    place = Territory.objects.of(organization).filter(pk=wanted).first()
    if place is None or AppCode.DMS not in apps_running_at(place):
        raise NotFound("Territory not found.")
    return place.pk


def picker_fit(organization, request) -> Q | None:
    """The filter a picker's `?territory=` asks for, or None when it asks for none."""
    asked = request.query_params.get("territory")
    if not asked:
        return None
    return items_fitting_q(dms_territory(organization, asked), item_root())
