"""
PAYMENTS MADE to vendors, and the bills each one settles.
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone

from products.accounts.models.bills import Bill
from products.accounts.models.payments_received import PaymentMode
from products.shared.homes import DEALERSHIP_RECORD
from products.shared.models import BankAccount, Vendor
from shared.base_models import TerritoryScopedModel

# ---- Payments Made (what we pay vendors, against their bills) ----------------


class PaymentMadeStatus(models.TextChoices):
    """Recorded -> Void, as Payments Received. Amounts never change once recorded."""

    RECORDED = "RECORDED", "Recorded"
    VOID = "VOID", "Void"


class PaidThrough(models.TextChoices):
    """Where the money went out from."""

    BANK = "BANK", "Bank account"
    CASH = "CASH", "Cash in hand"


class PaymentMade(TerritoryScopedModel):
    """
    A PAYMENT TO A VENDOR -- Payments Received, mirrored (the owner, 2026-12-15).
    One payment settles one or more OPEN / PARTIALLY PAID bills of ONE vendor;
    the amounts set against the bills must add up to the amount paid (no advances
    yet). Each bill moves Open -> Partially paid -> Paid. VOIDING a payment puts
    every bill it touched back. Numbered PM/<3-char code>/<FY4>/<NNNN> and keeps
    its number when voided. Filed where its first bill is.
    """

    home_kinds = DEALERSHIP_RECORD

    payment_no = models.CharField(max_length=32)
    status = models.CharField(
        max_length=20, choices=PaymentMadeStatus.choices, default=PaymentMadeStatus.RECORDED
    )
    payment_date = models.DateField(default=timezone.localdate)

    vendor = models.ForeignKey(
        Vendor, on_delete=models.PROTECT, null=True, blank=True, related_name="payments_made"
    )
    vendor_name = models.CharField(max_length=255, blank=True, default="")

    amount = models.DecimalField(max_digits=14, decimal_places=2)
    bank_charges = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    mode = models.CharField(
        max_length=20, choices=PaymentMode.choices, default=PaymentMode.BANK_TRANSFER
    )
    reference_no = models.CharField(max_length=100, blank=True, default="")
    paid_through = models.CharField(
        max_length=10, choices=PaidThrough.choices, default=PaidThrough.BANK
    )
    bank_account = models.ForeignKey(
        BankAccount, on_delete=models.PROTECT, null=True, blank=True, related_name="payments_made"
    )

    notes = models.TextField(blank=True, default="")
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.TextField(blank=True, default="")

    class Meta:
        db_table = "accounts_payment_made"
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "-payment_date", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["payment_no"], name="uq_accounts_payment_made_no"),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="accounts_payment_made_amount_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(bank_charges__gte=0),
                name="accounts_payment_made_charges_non_negative",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(paid_through=PaidThrough.BANK, bank_account__isnull=False)
                    | (
                        ~models.Q(paid_through=PaidThrough.BANK)
                        & models.Q(bank_account__isnull=True)
                    )
                ),
                name="accounts_payment_made_bank_consistency",
            ),
        ]
        ordering = ["-payment_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.payment_no} ({self.status})"


class PaymentMadeAllocation(TerritoryScopedModel):
    """How much of a payment went to each bill."""

    home_follows = ("payment",)

    payment = models.ForeignKey(PaymentMade, on_delete=models.CASCADE, related_name="allocations")
    bill = models.ForeignKey(Bill, on_delete=models.PROTECT, related_name="payment_allocations")
    amount = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        db_table = "accounts_payment_made_split"
        indexes = [
            models.Index(fields=["territory_id", "payment_id"]),
            models.Index(fields=["territory_id", "bill_id"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["payment", "bill"], name="uq_accounts_payment_made_allocation"
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="accounts_payment_made_allocation_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.payment_id} -> {self.bill_id}: {self.amount}"
