"""Reading a request's query string the same way everywhere."""

from __future__ import annotations

import datetime

from shared.exceptions import InvalidInputError


def date_param(request, name: str) -> datetime.date | None:
    """`?from=2026-12-24` as a date; None when it is not there."""
    raw = (request.query_params.get(name) or "").strip()
    if not raw:
        return None
    try:
        return datetime.date.fromisoformat(raw)
    except ValueError:
        raise InvalidInputError(f"“{name}” must be a date like 2026-12-24.") from None
