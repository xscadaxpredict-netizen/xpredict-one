"""
COMMISSION PAID OUT to agents, for a DMS quotation or enquiry.
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone

from products.shared.homes import DEALERSHIP_RECORD
from shared.base_models import OwnedRecord, TerritoryScopedModel

# ============================================================================
# AgentPayout: each instalment; its proof is kept as `RecordFile`s
# ============================================================================

class AgentPayout(TerritoryScopedModel, OwnedRecord):
    """
    Individual installment payout towards an agent deal commission or enquiry lead fee.
    """

    # Filed where its author works: its quotation and enquiry are both optional (merge, 2026-11-23).
    home_kinds = DEALERSHIP_RECORD

    quotation = models.ForeignKey(
        "dms_sales.Quotation",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="payouts",
    )
    enquiry = models.ForeignKey(
        "dms_sales.Enquiry",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="lead_fee_payouts",
    )
    # "COMMISSION" or "LEAD_FEE"
    payout_type = models.CharField(max_length=20, default="COMMISSION")
    agent_id = models.UUIDField(null=True, blank=True, db_index=True)
    agent_name = models.CharField(max_length=255, blank=True, default="")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_ref = models.CharField(max_length=100)
    paid_at = models.DateTimeField(default=timezone.now)
    notes = models.TextField(blank=True, default="")
    created_by_user_id = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "accounts_commission_payout"
        indexes = [
            models.Index(fields=["territory_id", "-paid_at"]),
            models.Index(fields=["quotation", "-paid_at"]),
            models.Index(fields=["enquiry", "-paid_at"]),
        ]
        ordering = ["-paid_at"]

    def __str__(self) -> str:
        return f"Payout {self.amount} for {self.agent_name} ({self.payment_ref})"
