"""
SALES RETURNS and CREDIT NOTES.
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone

from products.accounts.models.invoices import Invoice, InvoiceItem
from products.accounts.models.payments_received import PaymentMode
from products.shared.homes import DEALERSHIP_RECORD
from products.shared.models import (
    BankAccount,
    Contact,
    Customer,
    ProductCatalog,
    SalesOrder,
    TaxMode,
)
from shared.base_models import TerritoryScopedModel


class SalesReturnStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    RECEIVED = "RECEIVED", "Received"
    CANCELLED = "CANCELLED", "Cancelled"


class SalesReturn(TerritoryScopedModel):
    """
    A customer's physical return of goods, either linked to an Invoice / Sales
    Order or created standalone for a Customer.
    """

    home_kinds = DEALERSHIP_RECORD

    return_no = models.CharField(max_length=24)
    status = models.CharField(
        max_length=20, choices=SalesReturnStatus.choices, default=SalesReturnStatus.DRAFT
    )
    return_date = models.DateField(default=timezone.localdate)
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, null=True, blank=True, related_name="sales_returns"
    )
    contact = models.ForeignKey(
        Contact, on_delete=models.PROTECT, null=True, blank=True, related_name="sales_returns"
    )
    sales_order = models.ForeignKey(
        SalesOrder, on_delete=models.PROTECT, null=True, blank=True, related_name="sales_returns"
    )
    invoice = models.ForeignKey(
        Invoice, on_delete=models.PROTECT, null=True, blank=True, related_name="sales_returns"
    )
    customer_name = models.CharField(max_length=255, blank=True, default="")
    reason = models.CharField(max_length=255, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    received_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "accounts_sales_return"
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["return_no"], name="uq_accounts_sales_return_no"),
        ]
        ordering = ["-return_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.return_no} ({self.status})"


class SalesReturnItem(TerritoryScopedModel):
    """A returned line item on a SalesReturn."""

    home_follows = ("sales_return",)

    sales_return = models.ForeignKey(SalesReturn, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        ProductCatalog,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sales_return_items",
    )
    invoice_item = models.ForeignKey(
        InvoiceItem,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sales_return_items",
    )
    description = models.CharField(max_length=500)
    hsn_code = models.CharField(max_length=20, blank=True, default="")
    unit = models.CharField(max_length=20, blank=True, default="")
    quantity = models.PositiveIntegerField(default=1)
    rate = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=18)

    class Meta:
        db_table = "accounts_sales_return_line"
        indexes = [models.Index(fields=["territory_id", "sales_return_id"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="accounts_sales_return_item_quantity_positive",
            ),
        ]
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.description} x{self.quantity}"


class CreditNoteStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    CLOSED = "CLOSED", "Closed"
    VOID = "VOID", "Void"


class CreditNote(TerritoryScopedModel):
    """
    A financial & GST credit note issued to a customer—created from a Sales
    Return / Invoice or standalone—and settled by applying to an Invoice or
    recording a Refund.
    """

    home_kinds = DEALERSHIP_RECORD

    credit_note_no = models.CharField(max_length=24)
    status = models.CharField(
        max_length=20, choices=CreditNoteStatus.choices, default=CreditNoteStatus.OPEN
    )
    credit_date = models.DateField(default=timezone.localdate)
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, null=True, blank=True, related_name="credit_notes"
    )
    contact = models.ForeignKey(
        Contact, on_delete=models.PROTECT, null=True, blank=True, related_name="credit_notes"
    )
    invoice = models.ForeignKey(
        Invoice, on_delete=models.PROTECT, null=True, blank=True, related_name="credit_notes"
    )
    sales_return = models.ForeignKey(
        SalesReturn, on_delete=models.PROTECT, null=True, blank=True, related_name="credit_notes"
    )
    reason = models.CharField(max_length=255, blank=True, default="")

    seller_name = models.CharField(max_length=255, blank=True, default="")
    seller_gstin = models.CharField(max_length=15, blank=True, default="")
    seller_state = models.CharField(max_length=100, blank=True, default="")
    seller_state_code = models.CharField(max_length=2, blank=True, default="")

    buyer_name = models.CharField(max_length=255, blank=True, default="")
    buyer_gstin = models.CharField(max_length=15, blank=True, default="")
    place_of_supply = models.CharField(max_length=100, blank=True, default="")
    place_of_supply_code = models.CharField(max_length=2, blank=True, default="")

    tax_mode = models.CharField(max_length=10, choices=TaxMode.choices, default=TaxMode.INTRA)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    cgst = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    sgst = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    igst = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    round_off = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    credits_used = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    balance_remaining = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    notes = models.TextField(blank=True, default="")
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.TextField(blank=True, default="")

    class Meta:
        db_table = "accounts_credit_note"
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["credit_note_no"], name="uq_accounts_credit_note_no"),
        ]
        ordering = ["-credit_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.credit_note_no} ({self.status})"


class CreditNoteItem(TerritoryScopedModel):
    """A line item on a CreditNote."""

    home_follows = ("credit_note",)

    credit_note = models.ForeignKey(CreditNote, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        ProductCatalog,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="credit_note_items",
    )
    description = models.CharField(max_length=500)
    hsn_code = models.CharField(max_length=20, blank=True, default="")
    unit = models.CharField(max_length=20, blank=True, default="")
    quantity = models.PositiveIntegerField(default=1)
    rate = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=18)
    taxable_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    cgst_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    sgst_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    igst_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    class Meta:
        db_table = "accounts_credit_note_line"
        indexes = [models.Index(fields=["territory_id", "credit_note_id"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="accounts_credit_note_item_quantity_positive",
            ),
        ]
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.description} x{self.quantity}"


class CreditNoteApplicationKind(models.TextChoices):
    INVOICE_CREDIT = "INVOICE_CREDIT", "Applied to Invoice"
    REFUND = "REFUND", "Refund"


class CreditNoteApplication(TerritoryScopedModel):
    """Records how a CreditNote's balance was used: applied to an Invoice or refunded."""

    home_follows = ("credit_note",)

    credit_note = models.ForeignKey(
        CreditNote, on_delete=models.CASCADE, related_name="applications"
    )
    kind = models.CharField(max_length=20, choices=CreditNoteApplicationKind.choices)
    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="credit_applications",
    )
    bank_account = models.ForeignKey(
        BankAccount,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="credit_note_refunds",
    )
    payment_mode = models.CharField(
        max_length=20, choices=PaymentMode.choices, blank=True, default=""
    )
    reference_no = models.CharField(max_length=100, blank=True, default="")
    applied_date = models.DateField(default=timezone.localdate)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "accounts_credit_note_use"
        indexes = [
            models.Index(fields=["territory_id", "credit_note_id"]),
            models.Index(fields=["territory_id", "invoice_id"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="accounts_credit_note_application_amount_positive",
            ),
        ]
        ordering = ["-applied_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.credit_note_id} {self.kind} {self.amount}"
