"""
FILES KEPT WITH A RECORD -- one table for every app (the owner, 2026-12-24): the signed copy of a
purchase order, a vendor's own bill, proof of a payment, a delivery note. There were six tables with
the same four columns, one per kind of record.
"""

from __future__ import annotations

import posixpath
from functools import reduce
from operator import or_

from django.db import models
from django.utils import timezone

from shared.base_models import TerritoryScopedModel

#: The records a file may be kept with: the link's name, and the folder its files go to (the
#: folders they always went to, so a file saved before 2026-12-24 is where it was).
#: ONE MORE KIND: a link below, a line here, and a migration that remakes `file_of_one_record`.
KEPT_WITH: dict[str, str] = {
    "purchase_order": "purchase/orders",
    "bill": "accounts/bills",
    "payment_made": "accounts/payments_made",
    "payment_received": "sales/payments_received",
    "commission_payout": "sales/agent_payouts",
    "goods_receive": "inventory/receives",
}


def file_folder(instance: RecordFile, filename: str) -> str:
    """`<the record's folder>/<year>/<month>/<file>`."""
    return posixpath.join(KEPT_WITH[instance.kept_with], timezone.now().strftime("%Y/%m"), filename)


def _of_exactly_one_record() -> models.Q:
    return reduce(
        or_,
        (
            models.Q(**{f"{other}__isnull": other != link for other in KEPT_WITH})
            for link in KEPT_WITH
        ),
    )


def _kept_with(model: str) -> models.ForeignKey:
    return models.ForeignKey(
        model, on_delete=models.CASCADE, null=True, blank=True, related_name="attachments"
    )


class RecordFile(TerritoryScopedModel):
    """
    A file of EXACTLY ONE record, which goes with it. A real link per kind of record, not a type and
    an id: the database itself then refuses a file of nothing, and removes it with its record.
    """

    # Lives where its record does, and was made in whichever app that was.
    home_follows = tuple(KEPT_WITH)
    source_follows = "record"

    purchase_order = _kept_with("shared.PurchaseOrder")
    bill = _kept_with("product_accounts.Bill")
    payment_made = _kept_with("product_accounts.PaymentMade")
    payment_received = _kept_with("product_accounts.PaymentReceived")
    commission_payout = _kept_with("product_accounts.AgentPayout")
    goods_receive = _kept_with("product_inventory.GoodsReceive")

    file = models.FileField(upload_to=file_folder)
    file_name = models.CharField(max_length=255, blank=True, default="")
    file_size = models.PositiveIntegerField(default=0)
    mime_type = models.CharField(max_length=100, blank=True, default="")

    class Meta:
        db_table = "shared_file"
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(condition=_of_exactly_one_record(), name="file_of_one_record"),
        ]

    @property
    def kept_with(self) -> str:
        return next(link for link in KEPT_WITH if getattr(self, f"{link}_id") is not None)

    def __str__(self) -> str:
        return self.file_name or str(self.id)
