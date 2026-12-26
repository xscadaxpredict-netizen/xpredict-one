"""
PAYMENTS RECEIVED from customers, and the invoices each one settles.
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone

from products.accounts.models.invoices import Invoice
from products.shared.homes import DEALERSHIP_RECORD
from products.shared.models import BankAccount, Contact, Customer
from shared.base_models import TerritoryScopedModel

# ============================================================================
# Payments Received (customer receipts allocated against open invoices)
# ============================================================================


class PaymentStatus(models.TextChoices):
    """Recorded -> Void. Immutable amounts/allocations once recorded."""

    RECORDED = "RECORDED", "Recorded"
    VOID = "VOID", "Void"


class PaymentMode(models.TextChoices):
    CASH = "CASH", "Cash"
    CHEQUE = "CHEQUE", "Cheque"
    BANK_TRANSFER = "BANK_TRANSFER", "Bank transfer"
    UPI = "UPI", "UPI"
    CARD = "CARD", "Card"
    OTHER = "OTHER", "Other"


class DepositKind(models.TextChoices):
    """Where the received funds landed (for future Books / reconciliation)."""

    BANK = "BANK", "Bank account"
    CASH = "CASH", "Cash in hand"
    UNDEPOSITED_FUNDS = "UNDEPOSITED_FUNDS", "Undeposited funds"


class PaymentReceived(TerritoryScopedModel):
    """
    A customer payment receipt (Zoho Books style). One payment can settle one
    or more open invoices of the same customer; advances/overpayments are
    refused in v1. Keeps its number (`PAY/<CODE>/<FY4>/<NNNN>`) if voided.
    """

    home_kinds = DEALERSHIP_RECORD

    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payments_received",
    )
    contact = models.ForeignKey(
        Contact,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payments_received",
    )
    customer_name = models.CharField(max_length=255, blank=True, default="")

    payment_no = models.CharField(max_length=32)
    status = models.CharField(
        max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.RECORDED
    )
    payment_date = models.DateField(default=timezone.localdate)

    amount = models.DecimalField(max_digits=14, decimal_places=2)
    bank_charges = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    mode = models.CharField(
        max_length=20, choices=PaymentMode.choices, default=PaymentMode.BANK_TRANSFER
    )
    reference_no = models.CharField(max_length=100, blank=True, default="")

    deposit_kind = models.CharField(
        max_length=20, choices=DepositKind.choices, default=DepositKind.BANK
    )
    bank_account = models.ForeignKey(
        BankAccount,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payments_received",
    )

    notes = models.TextField(blank=True, default="")
    recorded_at = models.DateTimeField(null=True, blank=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.TextField(blank=True, default="")

    class Meta:
        db_table = "accounts_payment_received"
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "-payment_date", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["payment_no"], name="uq_payment_received_no"),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="payment_received_amount_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(bank_charges__gte=0),
                name="payment_received_bank_charges_non_negative",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(deposit_kind=DepositKind.BANK, bank_account__isnull=False)
                    | (
                        ~models.Q(deposit_kind=DepositKind.BANK)
                        & models.Q(bank_account__isnull=True)
                    )
                ),
                name="payment_received_deposit_bank_consistency",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.payment_no} ({self.status})"


class PaymentAllocation(TerritoryScopedModel):
    """Links a PaymentReceived to each Invoice it settles and by how much."""

    home_follows = ("payment",)

    payment = models.ForeignKey(
        PaymentReceived, on_delete=models.CASCADE, related_name="allocations"
    )
    invoice = models.ForeignKey(
        Invoice, on_delete=models.PROTECT, related_name="payment_allocations"
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        db_table = "accounts_payment_received_split"
        indexes = [
            models.Index(fields=["territory_id", "payment_id"]),
            models.Index(fields=["territory_id", "invoice_id"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["payment", "invoice"],
                name="uq_payment_allocation_payment_invoice",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="payment_allocation_amount_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.payment_id} -> {self.invoice_id}: {self.amount}"
