"""
How a document's GST is split -- on invoices, credit notes, purchase orders and bills.
"""

from __future__ import annotations

from django.db import models


class TaxMode(models.TextChoices):
    """Same state as the seller: CGST + SGST, half each. Another state: IGST."""

    INTRA = "INTRA", "CGST + SGST"
    INTER = "INTER", "IGST"
