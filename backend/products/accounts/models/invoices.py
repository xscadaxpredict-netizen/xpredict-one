"""
TAX INVOICES and their lines.
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone

from products.shared.homes import DEALERSHIP_RECORD
from products.shared.models import BankAccount, Contact, Customer, ProductCatalog, TaxMode
from shared.base_models import TerritoryScopedModel

# ============================================================================
# Invoices (the owner, 2026-11-30) -- a TAX INVOICE, from a confirmed order or
# on its own
# ============================================================================


class InvoiceStatus(models.TextChoices):
    """
    Sent -> Partially paid -> Paid, or Void.
    NO DRAFT (2026-11-30): the screen shows the whole invoice for review --
    nothing saved -- and Create saves it numbered and final. A tax invoice is
    a legal document; a VOID one keeps its number (GST: consecutive, never
    reused) and is never deleted.
    """

    SENT = "SENT", "Sent"
    PARTIALLY_PAID = "PARTIALLY_PAID", "Partially paid"
    PAID = "PAID", "Paid"
    VOID = "VOID", "Void"


#: An invoice that still counts: one per sales order (the owner: no partial invoicing).
LIVE_INVOICE_STATUSES = (
    InvoiceStatus.SENT,
    InvoiceStatus.PARTIALLY_PAID,
    InvoiceStatus.PAID,
)

#: Invoices that can still receive payments.
PAYABLE_INVOICE_STATUSES = (
    InvoiceStatus.SENT,
    InvoiceStatus.PARTIALLY_PAID,
)


class InvoiceReturnStatus(models.TextChoices):
    """
    A TAG BESIDE THE PAYMENT STATUS, never instead of it (the owner, 2026-12-15):
    how much of the invoice's goods came back on RECEIVED sales returns. Set by
    Accounts (`set_invoice_return_status`), which owns sales returns.
    """

    NONE = "NONE", "Not returned"
    PARTIALLY_RETURNED = "PARTIALLY_RETURNED", "Partially returned"
    RETURNED = "RETURNED", "Returned"


#: What each invoice status may become (2026-11-30). There is no draft.
INVOICE_MOVES = {
    InvoiceStatus.SENT: {InvoiceStatus.VOID},
    InvoiceStatus.VOID: set(),
}


class Invoice(TerritoryScopedModel):
    """
    A TAX INVOICE, Zoho's kind (the owner, 2026-11-30). Two ways in, one review:

    - FROM A CONFIRMED SALES ORDER (one per order): the review page shows the
      order's lines, read-only -- wrong lines mean void the order and redo it --
      and Create moves the order to Invoiced.
    - STANDALONE (Invoices -> New Invoice): everything typed on the form. A
      company and/or contact may be picked to fill it in -- or the customer is
      typed as new and the invoice is linked to nothing (the owner,
      2026-12-01). No order, no enquiry, nothing else moves.

    No payment terms and no due date (the owner, 2026-12-01).

    Nothing is saved until Create, which numbers it (IN/DLM/2627/0001 -- 16
    characters, GST Rule 46) and copies who sells and who buys as they are.

    THE FIGURES ARE STORED, NOT GENERATED: the CGST / SGST / IGST split depends
    on the place of supply, and a legal document's amounts must never change
    after it is made, whatever happens to the order, the item or the rounding.
    """

    # Its history, and what its status may become (`move_status()`).
    history_document = "INVOICE"
    status_moves = INVOICE_MOVES

    # FILED LIKE ANY RECORD A PERSON MAKES: an order's invoice at its
    # enquiry's territory (the service sets it), a standalone one where the
    # person files records (`home_for`). An order's invoice is seen when its
    # enquiry is; a standalone one by its territory (`list_invoices`).
    home_kinds = DEALERSHIP_RECORD

    enquiry = models.ForeignKey(
        "dms_sales.Enquiry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="invoices",
    )
    sales_order = models.ForeignKey(
        "shared.SalesOrder",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="invoices",
    )
    # WHO IT IS FOR: an order's invoice copies its enquiry's; a standalone one
    # names them if picked -- or neither, for a customer typed as new.
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, null=True, blank=True, related_name="invoices"
    )
    contact = models.ForeignKey(
        Contact, on_delete=models.PROTECT, null=True, blank=True, related_name="invoices"
    )

    invoice_no = models.CharField(max_length=16)
    status = models.CharField(
        max_length=20, choices=InvoiceStatus.choices, default=InvoiceStatus.SENT
    )
    invoice_date = models.DateField(default=timezone.localdate)
    # Typed on the form, optional (the owner, 2026-12-01): a TIN, and the
    # customer's purchase order number.
    tin = models.CharField(max_length=20, blank=True, default="")
    po_number = models.CharField(max_length=50, blank=True, default="")

    # WHO SELLS -- the territory the invoice is filed at, copied when made.
    seller_name = models.CharField(max_length=255, blank=True, default="")
    seller_gstin = models.CharField(max_length=15, blank=True, default="")
    seller_pan = models.CharField(max_length=10, blank=True, default="")
    seller_address = models.TextField(blank=True, default="")
    seller_state = models.CharField(max_length=100, blank=True, default="")
    seller_state_code = models.CharField(max_length=2, blank=True, default="")
    seller_phone = models.CharField(max_length=32, blank=True, default="")
    seller_email = models.EmailField(blank=True, default="")

    # WHO BUYS -- from the order, else the company / contact, as reviewed.
    buyer_name = models.CharField(max_length=255, blank=True, default="")
    buyer_gstin = models.CharField(max_length=15, blank=True, default="")  # blank = B2C
    # Taken from the GSTIN (its 3rd to 12th characters, 2026-12-01): blank with it.
    buyer_pan = models.CharField(max_length=10, blank=True, default="")
    contact_person = models.CharField(max_length=255, blank=True, default="")
    phone = models.CharField(max_length=20, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    billing_address = models.TextField(blank=True, default="")
    shipping_address = models.TextField(blank=True, default="")
    # PLACE OF SUPPLY: a state on the GST list; decides the tax.
    place_of_supply = models.CharField(max_length=100, blank=True, default="")
    place_of_supply_code = models.CharField(max_length=2, blank=True, default="")

    tax_mode = models.CharField(max_length=10, choices=TaxMode.choices, default=TaxMode.INTRA)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    cgst = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    sgst = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    igst = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    round_off = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    amount_paid = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    balance_due = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    # Of `amount_paid`, how much was settled by credit notes rather than money.
    credits_applied = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    return_status = models.CharField(
        max_length=20, choices=InvoiceReturnStatus.choices, default=InvoiceReturnStatus.NONE
    )

    # Printed so the customer knows where to pay.
    bank_account = models.ForeignKey(
        BankAccount, on_delete=models.SET_NULL, null=True, blank=True, related_name="invoices"
    )
    terms = models.TextField(blank=True, default="")
    notes = models.TextField(blank=True, default="")

    issued_at = models.DateTimeField(null=True, blank=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.TextField(blank=True, default="")

    class Meta:
        db_table = "accounts_invoice"
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["invoice_no"], name="uq_invoice_no"),
            # An enquiry only with its order. An order may have NO enquiry (a
            # direct order, or one from a quote without one, 2026-12-02) -- the
            # old "both or neither" made those orders impossible to invoice
            # (found 2026-12-15).
            models.CheckConstraint(
                condition=models.Q(enquiry__isnull=True) | models.Q(sales_order__isnull=False),
                name="invoice_enquiry_needs_order",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.invoice_no} ({self.status})"


class InvoiceItem(TerritoryScopedModel):
    """
    A line on an invoice, IN THE QUOTE'S AND THE ORDER'S SHAPE (the owner,
    2026-11-30: one structure from quote to order to invoice): base price,
    margin %, tax %. Copied from its order's line, or (standalone) typed or
    picked from Items. `rate` is the price per unit before tax -- the base with
    its margin -- rounded to paise; every amount is rounded and stored.
    """

    home_follows = ("invoice",)

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        ProductCatalog,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invoice_items",
    )
    description = models.CharField(max_length=500)
    hsn_code = models.CharField(max_length=20, blank=True, default="")
    unit = models.CharField(max_length=20, blank=True, default="")
    quantity = models.PositiveIntegerField(default=1)
    base_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    margin = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    rate = models.DecimalField(max_digits=14, decimal_places=2)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=18)
    taxable_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    cgst_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    sgst_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    igst_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    class Meta:
        db_table = "accounts_invoice_line"
        indexes = [models.Index(fields=["territory_id", "invoice_id"])]
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.description} x{self.quantity}"
