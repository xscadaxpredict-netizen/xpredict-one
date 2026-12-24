"""
THE AMC TYPES A RECORD MAY NAME (R4 and Q123, the owner 2026-12-19) -- one rule
for everything that names one: an AMC plan (Services), an AMC quotation and an
AMC sales order (Sales).

THE RULE: a record filed at a territory is offered that territory's own ACTIVE
types and the organisation's SHARED ones (`amc_types_fitting_q()`), and may keep
the one it already has whatever happened to it since.

WHY HERE: the types belong to SMS's `site_services`, whose models Sales may not
import (import-linter). Sales asks this module, and this module finds the model by name
(`AMC_TYPE_MODEL`) -- the one line to change if the types move to another app.
"""

from __future__ import annotations

import uuid

from django.apps import apps
from django.db.models import Q, QuerySet

from shared.exceptions import InvalidInputError

AMC_TYPE_MODEL = ("sms_services", "AmcPlanType")


def _types() -> QuerySet:
    return apps.get_model(*AMC_TYPE_MODEL).all_territories.all()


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
    return _types().filter(amc_types_at(territory_id), is_active=True).order_by("name")


def amc_type_for_record(type_id, territory_id, *, kept_id=None):
    """
    The type a record is being saved with. `kept_id`: the one it already has,
    which it may keep. One that does not fit the record's territory looks like
    one that does not exist.
    """
    if not type_id:
        raise InvalidInputError(message="Choose the AMC type.")
    keeping = kept_id is not None and str(kept_id) == str(type_id)
    types = _types().filter(id=type_id)
    if not keeping:
        types = types.filter(amc_types_at(territory_id))
    plan_type = types.first()
    if plan_type is None:
        raise InvalidInputError(message="That AMC type no longer exists. Pick it again.")
    if not keeping and not plan_type.is_active:
        raise InvalidInputError(message=f"The AMC type {plan_type.name} is inactive.")
    return plan_type
