"""
A RECORD'S OWNER, shared by Sales and Services (the owner, 2026-12-09).

Every main record (13 of them -- `OwnedRecord` in `shared/base_models.py`) has
an Owner: the creator unless a form names somebody else, changed by EDITING the
record (no separate action, no permission of its own). FOR NOW IT DECIDES
NOTHING about who sees a record -- the owner is to set those rules later.

- `checked_owner()`: the one check -- the person must be one of the
  organisation's DMS people (`dms_people()`). Called by the views, which hold
  the organisation (the control plane), as they do `home_for()` for a record's
  territory; the services then store the id they are handed.
- `owner_choices()`: who a form's Owner picker offers.
- `owner_of()`: `{id, name}` for a record's API, names looked up once per
  response.
"""

from __future__ import annotations

import uuid

from core.organizations.selectors import dms_people
from shared.exceptions import FieldError, InvalidInputError

OWNER_FIELD = "owner_user_id"


def owner_choices(organization) -> list[dict]:
    return [{"id": str(p.user_id), "name": p.name} for p in dms_people(organization=organization)]


def checked_owner(organization, user_id) -> uuid.UUID:
    """The owner named on a form, if it is one of the organisation's DMS people."""
    try:
        wanted = uuid.UUID(str(user_id))
    except (TypeError, ValueError):
        wanted = None
    if wanted is None or wanted not in {p.user_id for p in dms_people(organization=organization)}:
        raise InvalidInputError(
            field_errors=[
                FieldError(
                    field=OWNER_FIELD,
                    code="invalid_owner",
                    detail="Choose an owner from the organisation's DMS people.",
                )
            ]
        )
    return wanted


def owner_input(organization, data: dict) -> dict:
    """
    `{owner_user_id: <checked id>}` when the form named an owner, else `{}` --
    spread into a service call: `services.update_x(..., **owner_input(org, data))`.
    The key is taken out of `data`, so a service reading `**fields` never sees it
    twice.
    """
    if OWNER_FIELD not in data:
        return {}
    value = data.pop(OWNER_FIELD)
    if value in (None, ""):
        return {}
    return {OWNER_FIELD: checked_owner(organization, value)}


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


def with_checked_owner(organization, data) -> dict:
    """
    A copy of a form's validated data with its owner checked
    (`checked_owner()`), for a view to hand to a service. An owner left empty
    is dropped: the record keeps its owner (a new one gets its creator).
    """
    data = dict(data)
    if OWNER_FIELD in data:
        value = data.pop(OWNER_FIELD)
        if value not in (None, ""):
            data[OWNER_FIELD] = checked_owner(organization, value)
    return data
