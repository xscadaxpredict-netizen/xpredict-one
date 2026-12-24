"""
Record numbers: <PREFIX>/<territory code>/<FY>/<NNNN> (the owner, 2026-11-26).

    ENQ/DLM/26-27/0001   QT/DLM/26-27/0001   OC/DLM/26-27/0001   REQ/DLM/26-27/0001

Shared by every app that numbers its records.

Each territory counts its own 1, 2, 3 per prefix and financial year, and the
CODE makes every number unique in the organisation: Delete territory moves
records across territories and they keep their numbers without colliding.
"""

from __future__ import annotations

import datetime
import uuid
from zoneinfo import ZoneInfo

from django.utils import timezone

from shared.exceptions import ConflictError

#: Indian financial year runs April to March; numbers restart each year.
FY_ZONE = ZoneInfo("Asia/Kolkata")


class TerritoryNeedsACodeError(ConflictError):
    """
    A record is being numbered at a territory with no code (2026-11-26). Codes
    are required from then on, but territories made earlier may have none:
    refused here, naming the territory, rather than a number with a hole in it.
    """

    code = "territory_code_missing"

    def __init__(self, name: str) -> None:
        super().__init__(
            message=(
                f"“{name}” has no code yet. Give it one in DMS settings → Territory "
                "Management, then try again: every number carries it (ENQ/DLM/26-27/0001)."
            )
        )


def financial_year_label(today: datetime.date) -> str:
    """26-27 for any date from 1 Apr 2026 to 31 Mar 2027."""
    start = today.year if today.month >= 4 else today.year - 1
    return f"{start % 100:02d}-{(start + 1) % 100:02d}"


def territory_code(territory_id: uuid.UUID) -> str:
    """The code of the territory a record is filed at (control database)."""
    from core.organizations.models import Territory

    territory = (
        Territory.objects.using("default").select_related("organization").get(pk=territory_id)
    )
    if not territory.code:
        raise TerritoryNeedsACodeError(territory.display_name)
    return territory.code


def next_number(model, field: str, prefix: str, territory_id: uuid.UUID, also: tuple = ()) -> str:
    """
    The next `<prefix>/<code>/<FY>/NNNN` for a record filed at `territory_id`.

    Runs inside the creating transaction and locks the territory's rows of
    `model` first, so two records saved at once queue up instead of reading
    the same last number.

    COUNTED BY THE NUMBER'S OWN PREFIX ACROSS THE WHOLE ORGANISATION (this
    tenant database), not by the territory's rows: a record moved in from
    elsewhere keeps its number, and a code once used by another territory can
    never be handed out twice. `all_territories`, never `objects`: the scoped
    manager would hide rows the caller may not see. The unique constraint on
    the number is the backstop.

    `also` names further (model, field) pairs that draw on the SAME series:
    OC numbers live on sales orders and on the sites made before sales orders
    existed (`ConfirmedSite.oc_number`), and must never repeat.
    """
    fy = financial_year_label(timezone.now().astimezone(FY_ZONE).date())
    head = f"{prefix}/{territory_code(territory_id)}/{fy}/"
    # Evaluated for the lock it takes, not for the rows.
    list(
        model.all_territories.select_for_update()
        .filter(territory_id=territory_id)
        .values_list("id", flat=True)
    )
    max_seq = 0
    for source, column in ((model, field), *also):
        taken = source.all_territories.filter(**{f"{column}__startswith": head})
        for number in taken.values_list(column, flat=True):
            tail = number[len(head):]
            if tail.isdigit():
                max_seq = max(max_seq, int(tail))
    return f"{head}{max_seq + 1:04d}"



def next_in_series(model, field: str, head: str, territory_id: uuid.UUID, also=()) -> str:
    """`head` + the next 4-digit count among numbers starting with `head`."""
    list(
        model.all_territories.select_for_update()
        .filter(territory_id=territory_id)
        .values_list("id", flat=True)
    )
    max_seq = 0
    for source, column in ((model, field), *also):
        taken = source.all_territories.filter(**{f"{column}__startswith": head})
        for number in taken.values_list(column, flat=True):
            tail = number[len(head):]
            if tail.isdigit():
                max_seq = max(max_seq, int(tail))
    return f"{head}{max_seq + 1:04d}"


def short_financial_year(day: datetime.date) -> str:
    """2627 for any date from 1 Apr 2026 to 31 Mar 2027 -- the 4-character year."""
    return financial_year_label(day).replace("-", "")
