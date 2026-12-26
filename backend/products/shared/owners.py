"""
A RECORD'S OWNER, shared by Sales and Services (the owner, 2026-12-09).

Every main record (13 of them -- `OwnedRecord` in `shared/base_models.py`) has
an Owner: the creator unless a form names somebody else, changed by EDITING the
record (no separate action, no permission of its own). THE OWNER SEES THE
RECORD (2026-12-09, step 1 of "who sees what"): it is one of the record's
people in the people test, beside the creator -- INSIDE the territory wall.

- EVERY FUNCTION TAKES THE VIEW, which knows the organisation and WHICH APP is
  asking (`app_code`): an SMS record's owner is one of SMS's people, a DMS
  one's of DMS's (the owner, 2026-12-24).
- `checked_owner()`: the one check -- the person must be able to SEE THE
  RECORD'S TERRITORY in that app (placed there or ticked for them, or the
  organisation's owner: `people_seeing_territory()`), else they could not see
  what they own.
  Called by the views, which hold the organisation (the control plane) and
  know the territory (`home_for()` for a new record, `territory_of()` for one
  that exists or its parent); the services then store the id they are handed.
- `owner_choices()`: who a form's Owner picker offers -- for a territory.
- `owner_of()`: `{id, name}` for a record's API, names looked up once per
  response.
"""

from __future__ import annotations

import uuid

from django.core.exceptions import ValidationError as DjangoValidationError

from core.organizations.selectors import people_in_app, people_seeing_territory
from shared.exceptions import FieldError, InvalidInputError

OWNER_FIELD = "owner_user_id"


def _people(view, territory_id):
    """Who may own a record filed at `territory_id` (unknown: anybody in the app)."""
    if territory_id:
        return people_seeing_territory(
            organization=view.organization, app=view.app_code, territory_id=territory_id
        )
    return people_in_app(organization=view.organization, app=view.app_code)


def owner_choices(view, territory_id=None) -> list[dict]:
    return [{"id": str(p.user_id), "name": p.name} for p in _people(view, territory_id)]


def territory_of(model, pk):
    """Where a record of `model` is filed (None: no such record, or no id at all)."""
    if not pk:
        return None
    try:
        return model.all_territories.filter(pk=pk).values_list("territory_id", flat=True).first()
    except (DjangoValidationError, ValueError):
        return None


def checked_owner(view, user_id, territory_id=None) -> uuid.UUID:
    """The owner named on a form, if they can see the record's territory."""
    try:
        wanted = uuid.UUID(str(user_id))
    except (TypeError, ValueError):
        wanted = None
    if wanted is None or wanted not in {p.user_id for p in _people(view, territory_id)}:
        raise InvalidInputError(
            field_errors=[
                FieldError(
                    field=OWNER_FIELD,
                    code="invalid_owner",
                    detail="Choose an owner who can see this record's territory.",
                )
            ]
        )
    return wanted


def owner_input(view, data: dict, *, territory_id) -> dict:
    """
    `{owner_user_id: <checked id>}` when the form named an owner, else `{}` --
    spread into a service call: `services.update_x(..., **owner_input(self, data))`.
    The key is taken out of `data`, so a service reading `**fields` never sees it
    twice.
    """
    if OWNER_FIELD not in data:
        return {}
    value = data.pop(OWNER_FIELD)
    if value in (None, ""):
        return {}
    return {OWNER_FIELD: checked_owner(view, value, territory_id)}


def owner_of(serializer, obj) -> dict | None:
    """The record's owner as `{id, name}`, names looked up once per response."""
    from core.accounts.models import User

    uid = getattr(obj, OWNER_FIELD, None)
    if not uid:
        return None
    cache = serializer.root.__dict__.setdefault("_owner_names", {})
    key = str(uid)
    if key not in cache:
        user = User.objects.using("default").filter(id=uid).first()
        cache[key] = (f"{user.first_name} {user.last_name}".strip() or user.email) if user else ""
    return {"id": key, "name": cache[key]}


def set_owner(record, owner_user_id) -> None:
    """Store an owner the view already checked (None: leave it as it is)."""
    if owner_user_id:
        record.owner_user_id = owner_user_id


def with_checked_owner(view, data, *, territory_id=None, record=None) -> dict:
    """
    A copy of a form's validated data with its owner checked
    (`checked_owner()`), for a view to hand to a service. An owner left empty
    is dropped: the record keeps its owner (a new one gets its creator).

    `record` is `(Model, pk)` when EDITING: where it is filed is looked up, and
    AN OWNER THE EDIT DID NOT CHANGE IS KEPT, unchecked. A form always sends the
    owner it shows, and two apps show one customer: without this, somebody in
    SMS could not save the phone number of a customer whose owner is in DMS
    only (2026-12-24).
    """
    data = dict(data)
    if OWNER_FIELD not in data:
        return data
    value = data.pop(OWNER_FIELD)
    if value in (None, ""):
        return data
    if record is not None:
        model, pk = record
        territory_id = territory_of(model, pk)
        now = model.all_territories.filter(pk=pk).values_list(OWNER_FIELD, flat=True).first()
        if now is not None and str(now) == str(value):
            return data
    data[OWNER_FIELD] = checked_owner(view, value, territory_id)
    return data
