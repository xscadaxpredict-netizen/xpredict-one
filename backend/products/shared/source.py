"""
WHICH APP A SHARED RECORD WAS MADE IN, and which app's lists show it (the owner, 2026-12-24;
`context/23-PLAN-SOURCE-APP.md`).

STORED: `source_app` on each shared record a person makes, and on its history lines ("done in").
The server fills it from the address the request came to (`current_app`, set by the tenant
middleware); no form sends it and an edit never changes it. A part of a record (an order's lines, a
customer's contact persons) has none of its own: it says whose it follows (`source_follows`).
A table only one app uses needs none either -- the table says it.

SEEN is a separate question, answered here and only here, so it can change without touching data.
IT IS NOT A PERMISSION: a person's territory, position and role decide what they may see of it.
"""

from __future__ import annotations

from django.db import models

from core.permissions.models import AppCode
from shared.base_models import app_now

#: Apps that see EVERY app's orders, because they work on them all. Any other app sees its own.
#: Not listed at all -- customers, vendors, items, bank accounts, AMC types -- is seen by every
#: app: a DMS customer hidden from Accounts would be typed in again, with a second balance.
SEES_EVERY: dict[str, frozenset[str]] = {
    # Invoiced in Accounts, packed in Inventory.
    "SalesOrder": frozenset({AppCode.ACCOUNTS, AppCode.INVENTORY}),
    # Bought by Procurement, billed in Accounts, received in Inventory.
    "PurchaseOrder": frozenset({AppCode.PROCUREMENT, AppCode.ACCOUNTS, AppCode.INVENTORY}),
}


class SourceAppRecord(models.Model):
    """For a shared record a person makes. After the record's base, as `OwnedRecord` is."""

    # The app it was made in ("Created in"). Refuses to be made with no app known.
    source_app = models.CharField(max_length=20, editable=False, default=app_now)

    class Meta:
        abstract = True


def seen_here_q(model: type[models.Model]) -> models.Q:
    """The `model` records the open app shows: every app's, or its own."""
    every = SEES_EVERY.get(model.__name__)
    here = app_now()
    return models.Q() if every is None or here in every else models.Q(source_app=here)
