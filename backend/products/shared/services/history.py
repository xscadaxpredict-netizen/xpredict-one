"""
A STATUS CHANGES ONLY THROUGH `move_status()` (the owner, 2026-11-28): the move must be one the
document allows (`status_moves` on its model), and is written down. A move it does not list is a
409, so a double click or a stale screen cannot confirm twice.

A quotation, a sales order and an invoice say their own `history_document` and `status_moves`, so
this module knows none of the apps they belong to. The ENQUIRY's status is never moved by hand:
DMS's `sync_enquiry_status()` works it out from its quotes and orders at the end of every action
on them, in the same transaction.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from products.shared.exceptions import InvalidStatusMoveError
from products.shared.models import Customer, SalesDocument, SalesStatusChange

if TYPE_CHECKING:
    from products.accounts.models import Invoice
    from products.dms.sales.models import Enquiry, Quotation
    from products.shared.models import SalesOrder


def record_change(
    *,
    enquiry: Enquiry | None,
    document: str,
    document_id: uuid.UUID,
    from_status: str,
    to_status: str,
    actor_user_id: uuid.UUID | None,
    reason: str = "",
    customer: Customer | None = None,
) -> None:
    """
    One line of history. A document made from an enquiry hangs it off the
    enquiry; one with none (a quote made on its own, 2026-12-02) off `customer`.
    """
    SalesStatusChange.objects.create(
        enquiry=enquiry,
        customer=None if enquiry is not None else customer,
        document=document,
        document_id=document_id,
        from_status=from_status or "",
        to_status=to_status,
        reason=reason or "",
        created_by_user_id=actor_user_id,
    )


def move_status(
    record: Quotation | SalesOrder | Invoice,
    to_status: str,
    *,
    actor_user_id: uuid.UUID | None,
    reason: str = "",
) -> None:
    """Move a quote, a sales order or an invoice to `to_status`, if its table allows it."""
    document = record.history_document
    from_status = record.status
    if to_status not in record.status_moves.get(from_status, set()):
        labels = dict(type(record)._meta.get_field("status").choices)
        raise InvalidStatusMoveError(
            document=SalesDocument(document).label.lower(),
            from_label=labels.get(from_status, from_status),
            to_label=labels.get(to_status, to_status),
        )
    record.status = to_status
    record.updated_by_user_id = actor_user_id
    record.save(update_fields=["status", "updated_by_user_id", "updated_at"])
    record_change(
        enquiry=record.enquiry,
        customer=getattr(record, "customer", None),
        document=document,
        document_id=record.id,
        from_status=from_status,
        to_status=to_status,
        actor_user_id=actor_user_id,
        reason=reason,
    )
