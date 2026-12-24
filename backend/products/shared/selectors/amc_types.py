"""
The AMC types a person sees, and those a record may name (R4): a territory's own active ones and the
organisation's shared ones.
"""

from __future__ import annotations

import uuid

from django.db.models import Q, QuerySet

from products.shared.models import AmcPlanType
from shared.base_models import NOT_SET, TerritoryScopeMissingError, allowed_territories, item_place

# ---------------------------------------------------------------------------
# AMC types (DMS settings -> Masters -> AMC Types, 2026-12-07)
# ---------------------------------------------------------------------------


def list_amc_types(*, fits: Q | None, active_only: bool = False) -> QuerySet[AmcPlanType]:
    """
    The AMC types that match `fits` (`amc_types_fitting_q()`; None: all of
    them), by name, with their clauses and documents and how many plans are on
    each (`plan_count`, every territory's -- a count, not the plans).

    `fits` IS SAID BY THE CALLER, never taken from the request's area: ticks do
    not widen types, and a shared one is seen outside its territory -- both of
    which the territory manager would get wrong.
    """
    from django.db.models import Count

    qs = AmcPlanType.all_territories.prefetch_related("clauses", "documents").annotate(
        plan_count=Count("plans", distinct=True)
    )
    if fits is not None:
        qs = qs.filter(fits)
    if active_only:
        qs = qs.filter(is_active=True)
    return qs.order_by("name", "created_at")


def visible_amc_types_q() -> Q | None:
    """The types the person asking sees (R4): the owner (or a script) all of them."""
    place = item_place.get()
    if place is NOT_SET:
        if allowed_territories.get() is None:
            return None
        raise TerritoryScopeMissingError(
            "AMC types were read with no work place decided (item_scope)."
        )
    if place is None or place.sees_everything:
        return None
    return amc_types_fitting_q(place.territory_id, place.root_id)


def get_amc_type(*, type_id: uuid.UUID | str) -> AmcPlanType | None:
    return list_amc_types(fits=visible_amc_types_q()).filter(id=type_id).first()


def amc_type_choices(*, territory_id: uuid.UUID | None) -> QuerySet[AmcPlanType]:
    """
    The AMC plan form's types: ACTIVE ones that fit the plan's territory (R4).
    No territory (a person with nowhere to file): none.
    """
    if territory_id is None:
        return AmcPlanType.all_territories.none()
    return list_amc_types(fits=amc_types_at(territory_id), active_only=True)


def amc_type_homes(
    *, organization, app: str, allowed: frozenset[uuid.UUID] | None
) -> list:
    """
    Where this person may file a new AMC type: the open territories running the
    app, of the kinds a type may live at (`AmcPlanType.home_kinds`), in tree
    order (New AMC Type's Territory field) -- the owner's to choose from;
    anybody else's `allowed` is the one place they work at (R4).
    """
    from core.organizations.models import UnitStatus
    from core.organizations.selectors import territories_running

    places = (
        territories_running(organization, app)
        .filter(kind__in=AmcPlanType.home_kinds)
        .exclude(status=UnitStatus.DISABLED)
        .select_related("organization")
    )
    if allowed is not None:
        places = places.filter(id__in=allowed)
    return list(places.order_by("path"))


def amc_types_fitting_q(territory_id, root_id) -> Q:
    """
    THE AMC TYPES THAT FIT ONE TERRITORY (R4, the owner 2026-12-19), the items'
    rule (`items_fitting_q()`): at the organisation (the root), its own; at a
    territory, its own and the organisation's SHARED ones; nowhere, the shared
    ones. A region's types no longer reach the dealers under it.
    """
    shared = Q(territory_id=root_id, shared=True)
    if territory_id is None:
        return shared
    if territory_id == root_id:
        return Q(territory_id=root_id)
    return Q(territory_id=territory_id) | shared


def root_above(territory_id) -> uuid.UUID | None:
    """The root of the organisation this territory is in."""
    from core.organizations.models import Territory
    from core.organizations.selectors import root_id_of

    place = Territory.objects.select_related("organization").filter(id=territory_id).first()
    return root_id_of(place.organization) if place else None


def amc_types_at(territory_id: uuid.UUID) -> Q:
    """The types a record filed at this territory may name."""
    return amc_types_fitting_q(territory_id, root_above(territory_id))


def offered_amc_types(territory_id: uuid.UUID) -> QuerySet:
    """What a form offers for a record filed at this territory, by name."""
    return AmcPlanType.all_territories.filter(amc_types_at(territory_id), is_active=True).order_by(
        "name"
    )
