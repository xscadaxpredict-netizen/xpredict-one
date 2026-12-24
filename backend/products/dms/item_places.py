"""
WHERE AN ITEM MAY BE PICKED (R3, the owner 2026-12-18), for the item pickers of
every DMS module -- Sales (quote, sales order, invoice, purchase order) and
Services (asset, work order, scheduled maintenance, service report).

A picker given `?territory=<id>` -- the territory of the record being edited --
offers only the items that fit it (`items_fitting_q()`); without one, the
items the person may see (`ProductCatalogManager`). The record's save checks it
again (`assert_lines_fit()`).

These take THE VIEW, which knows the organisation and WHICH APP is asking
(`app_code`): SMS's records are filed where SMS runs, DMS's where DMS does
(the owner, 2026-12-24).
"""

from __future__ import annotations

import uuid

from django.db.models import Q
from rest_framework.exceptions import NotFound

from core.organizations.models import Territory
from core.organizations.selectors import apps_running_at
from core.permissions.models import App
from products.dms.sales.models import items_fitting_q
from shared.base_models import ItemPlace, allowed_territories, item_place
from shared.exceptions import ConflictError


def item_root():
    """The organisation's root, as this request decided it (`item_place`)."""
    place = item_place.get()
    return place.root_id if isinstance(place, ItemPlace) else None


def running_territory(view, territory_id) -> uuid.UUID:
    """A territory of this organisation that runs the view's app -- 404 otherwise."""
    try:
        wanted = uuid.UUID(str(territory_id))
    except ValueError:
        raise NotFound("Territory not found.") from None
    place = Territory.objects.of(view.organization).filter(pk=wanted).first()
    if place is None or view.app_code not in apps_running_at(place):
        raise NotFound("Territory not found.")
    return place.pk


def picker_fit(view, request) -> Q | None:
    """The filter a picker's `?territory=` asks for, or None when it asks for none."""
    asked = request.query_params.get("territory")
    if not asked:
        return None
    return items_fitting_q(running_territory(view, asked), item_root())


def at_the_organisation(request) -> bool:
    """Whether this person works at the organisation itself (the root)."""
    return request.territory_id is not None and request.territory_id == item_root()


def filing_place(view, request, chosen, *, what: str) -> uuid.UUID | None:
    """
    WHERE A NEW ITEM OR BANK ACCOUNT GOES (R3, R4); None is the organisation's.
    The OWNER chooses: any territory of this organisation that runs the app.
    Anybody else's goes where they work -- naming another place is a 404.
    """
    if chosen is not None and view.membership.is_owner:
        place = running_territory(view, chosen)
        return None if place == item_root() else place
    if chosen is not None and chosen != request.territory_id:
        raise NotFound("Territory not found.")
    if at_the_organisation(request):
        return None
    if request.territory_id is None:
        raise ConflictError(
            code="no_home",
            message=f"You have no territory in {_app_name(view)} yet, so there is nowhere to "
            f"file {what}.",
        )
    return request.territory_id


def _app_name(view) -> str:
    return App.objects.filter(code=view.app_code).values_list("name", flat=True).first() or ""


def record_territory(view, territory_id) -> uuid.UUID:
    """
    The territory of a record this person is writing: one that runs the app AND
    that they see records of (their own or ticked) -- 404 otherwise.
    """
    place = running_territory(view, territory_id)
    allowed = allowed_territories.get()
    if allowed is not None and place not in allowed:
        raise NotFound("Territory not found.")
    return place
