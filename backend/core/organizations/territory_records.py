"""
A territory's RECORDS in the ORGANISATION'S OWN DATABASE (the tenant): moving
them from one territory to another, for Delete territory (the owner,
2026-11-24: "before deleting a territory the records in that territory must be
transferred to a different territory"). In core since T2b (2026-12-14), when
Territory Management moved to the Admin panel: it names no product -- it FINDS
every `TerritoryScopedModel` -- so core may hold it (products depend on core).

Every record type that carries a territory is a `TerritoryScopedModel`; they
are FOUND, not listed, so a record type added later is transferred too.
"""

from __future__ import annotations

import uuid

from django.apps import apps
from django.db import router, transaction

from shared.base_models import TerritoryScopedModel


def territory_record_models() -> list[type[TerritoryScopedModel]]:
    """Every concrete DMS record type that lives at a territory."""
    return [
        model
        for model in apps.get_models()
        if issubclass(model, TerritoryScopedModel) and not model._meta.abstract
    ]


def record_app(model) -> str:
    """
    The app a record type belongs to: `products.<app>.<module>` -- every DMS
    module is `products.dms.*`. Apps per territory (T3) ask it: an app's
    records are filed only where the app runs.
    """
    parts = model._meta.app_config.name.split(".")
    return parts[1] if parts[0] == "products" and len(parts) > 1 else ""


def record_apps() -> list[str]:
    """The apps that have records living at territories (today: DMS)."""
    return sorted({record_app(model) for model in territory_record_models()} - {""})


def count_territory_records(territory_id: uuid.UUID, app: str | None = None) -> int:
    """
    How many records live at this territory -- every app's for Delete's
    summary, one app's (`app`) for switching that app off there. An app with
    no record types counts 0 without touching the database.
    """
    return sum(
        model.all_territories.filter(territory_id=territory_id).count()
        for model in territory_record_models()
        if app is None or record_app(model) == app
    )


def territory_setting_models() -> list[type]:
    """
    Models that belong to a territory without being RECORDS filed there (R4,
    the owner 2026-12-19): items and bank accounts, where no territory means
    the organisation. Found by `moves_with_territory`; each says itself what may
    not move (`assert_may_move()`) and how it arrives (`move_territory()`).
    """
    return [m for m in apps.get_models() if getattr(m, "moves_with_territory", False)]


def count_territory_settings(territory_id: uuid.UUID, app: str | None = None) -> int:
    """
    How many of those this territory has. Apart from the records on purpose: they
    go along on Delete, but do not keep an app from being switched off there.
    """
    return sum(
        model.all_territories.filter(territory_id=territory_id).count()
        for model in territory_setting_models()
        if app is None or record_app(model) == app
    )


def transfer_territory_records(
    *, from_id: uuid.UUID, to_id: uuid.UUID, to_is_root: bool = False
) -> int:
    """
    Every DMS record at `from_id` now lives at `to_id`, and so do its items and
    bank accounts (`territory_setting_models()`; at the root those have no
    territory); answers how many moved. Whatever may not move refuses first.

    ONE TRANSACTION ON THE TENANT DATABASE, so a failure moves none.
    `all_territories`, the unfiltered manager, ON PURPOSE: this is the
    organisation-wide data fix the manager's docstring reserves it for. SAFE TO
    REPEAT: a second run finds nothing left at `from_id`.
    """
    record_models = territory_record_models()
    moved = 0
    settings_to = None if to_is_root else to_id
    with transaction.atomic(using=router.db_for_write(record_models[0])):
        for model in territory_setting_models():
            model.assert_may_move(from_id=from_id, to_id=settings_to)
        for model in record_models:
            # A record type with names unique at a territory says so itself.
            if hasattr(model, "assert_may_move"):
                model.assert_may_move(from_id=from_id, to_id=to_id)
        for model in territory_setting_models():
            moved += model.move_territory(from_id=from_id, to_id=settings_to)
        for model in record_models:
            moved += model.all_territories.filter(territory_id=from_id).update(
                territory_id=to_id
            )
    return moved
