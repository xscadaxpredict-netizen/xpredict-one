from __future__ import annotations

from django.db import models
from django.utils import timezone

from products.dms.purchase.models import PurchaseOrder, Vendor
from products.dms.sales.models import (
    DEALERSHIP_RECORD,
    BankAccount,
    Contact,
    Customer,
    Invoice,
    InvoiceItem,
    PaymentMode,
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

    sales_return = models.ForeignKey(
        SalesReturn, on_delete=models.CASCADE, related_name="items"
    )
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

    credit_note = models.ForeignKey(
        CreditNote, on_delete=models.CASCADE, related_name="items"
    )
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


# ---- Bills (vendor bills) ----------------------------------------------------


class BillStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    PARTIALLY_PAID = "PARTIALLY_PAID", "Partially paid"
    PAID = "PAID", "Paid"
    VOID = "VOID", "Void"


# A bill that still counts: one per purchase order (the owner, 2026-12-15).
LIVE_BILL_STATUSES = (BillStatus.OPEN, BillStatus.PARTIALLY_PAID, BillStatus.PAID)
# A bill a payment can still go against.
PAYABLE_BILL_STATUSES = (BillStatus.OPEN, BillStatus.PARTIALLY_PAID)


class Bill(TerritoryScopedModel):
    """
    A VENDOR'S BILL -- what we owe for goods or services bought (the owner,
    2026-12-15). Built the invoice's way, mirrored: the vendor is who sells,
    we are who buys.

    Two ways in, as invoices:
    - FROM A SENT PURCHASE ORDER (Accounts -> Purchase Orders -> Create bill):
      the order's vendor and lines, read-only. ONE LIVE BILL PER ORDER; another
      only after the first is voided.
    - STANDALONE (Accounts -> Bills -> New Bill): a vendor picked or added, the
      lines typed.

    Two numbers: the VENDOR'S own bill number, typed and required, and OURS,
    BL/<3-char code>/<FY4>/<NNNN>. No payment terms and no due date, no draft:
    a wrong bill is voided and made again. Open -> Partially paid -> Paid follow
    Payments Made; Void cancels it.

    THE FIGURES ARE STORED, NOT GENERATED, as an invoice's: a bill's amounts
    must not change after it is made.
    """

    home_kinds = DEALERSHIP_RECORD

    bill_no = models.CharField(max_length=24)
    vendor_bill_no = models.CharField(max_length=50)
    status = models.CharField(max_length=20, choices=BillStatus.choices, default=BillStatus.OPEN)
    bill_date = models.DateField(default=timezone.localdate)

    vendor = models.ForeignKey(
        Vendor, on_delete=models.PROTECT, null=True, blank=True, related_name="bills"
    )
    purchase_order = models.ForeignKey(
        PurchaseOrder, on_delete=models.PROTECT, null=True, blank=True, related_name="bills"
    )

    # WHO SELLS -- the vendor, copied when made (from the order, else the vendor).
    vendor_name = models.CharField(max_length=255, blank=True, default="")
    vendor_gstin = models.CharField(max_length=20, blank=True, default="")
    vendor_pan = models.CharField(max_length=15, blank=True, default="")
    contact_person = models.CharField(max_length=255, blank=True, default="")
    phone = models.CharField(max_length=20, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    vendor_address = models.TextField(blank=True, default="")
    source_of_supply = models.CharField(max_length=100, blank=True, default="")

    # WHO BUYS -- the territory the bill is filed at, copied when made.
    buyer_name = models.CharField(max_length=255, blank=True, default="")
    buyer_gstin = models.CharField(max_length=20, blank=True, default="")
    buyer_pan = models.CharField(max_length=15, blank=True, default="")
    buyer_address = models.TextField(blank=True, default="")
    buyer_state = models.CharField(max_length=100, blank=True, default="")
    buyer_phone = models.CharField(max_length=32, blank=True, default="")
    buyer_email = models.EmailField(blank=True, default="")

    tax_mode = models.CharField(max_length=10, choices=TaxMode.choices, default=TaxMode.INTRA)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    cgst = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    sgst = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    igst = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    round_off = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    amount_paid = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    balance_due = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    notes = models.TextField(blank=True, default="")
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.TextField(blank=True, default="")

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "-created_at"]),
            models.Index(fields=["territory_id", "vendor", "-bill_date"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["bill_no"], name="uq_accounts_bill_no"),
        ]
        ordering = ["-bill_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.bill_no} ({self.status})"


class BillItem(TerritoryScopedModel):
    """
    A line on a bill, IN THE PURCHASE ORDER'S SHAPE: quantity, rate, discount %,
    GST %. Copied from its order's line, or typed / picked from Items. Every
    amount is rounded and stored.
    """

    home_follows = ("bill",)

    bill = models.ForeignKey(Bill, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        ProductCatalog,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="bill_items",
    )
    item_name = models.CharField(max_length=255, blank=True, default="")
    description = models.CharField(max_length=500, blank=True, default="")
    hsn_code = models.CharField(max_length=20, blank=True, default="")
    unit = models.CharField(max_length=20, blank=True, default="")
    quantity = models.PositiveIntegerField(default=1)
    rate = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    discount_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=18)
    taxable_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    gst_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        indexes = [models.Index(fields=["territory_id", "bill_id"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="accounts_bill_item_quantity_positive",
            ),
        ]
        ordering = ["sort_order", "created_at"]

    def __str__(self) -> str:
        return f"{self.item_name or self.description} x{self.quantity}"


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


# ---- Expenses (money spent with no vendor bill) -------------------------------


class ExpenseStatus(models.TextChoices):
    RECORDED = "RECORDED", "Recorded"
    VOID = "VOID", "Void"


class ExpenseCategory(models.TextChoices):
    """What the money was spent on -- the expense head (Chart of Accounts later)."""

    TRAVEL = "TRAVEL", "Travel"
    FUEL = "FUEL", "Fuel & conveyance"
    FREIGHT = "FREIGHT", "Freight & courier"
    INSTALLATION = "INSTALLATION", "Installation & site expenses"
    REPAIRS = "REPAIRS", "Repairs & maintenance"
    RENT = "RENT", "Rent"
    UTILITIES = "UTILITIES", "Electricity & water"
    TELEPHONE = "TELEPHONE", "Telephone & internet"
    OFFICE = "OFFICE", "Office supplies & printing"
    PROFESSIONAL = "PROFESSIONAL", "Professional fees"
    SALARIES = "SALARIES", "Salaries & wages"
    MEALS = "MEALS", "Meals & refreshments"
    BANK_CHARGES = "BANK_CHARGES", "Bank charges"
    OTHER = "OTHER", "Other"


class Expense(TerritoryScopedModel):
    """
    MONEY SPENT WITH NO BILL TO PAY LATER -- fuel, travel, a courier, site costs
    (the owner, 2026-12-15). Recorded once it is paid: one amount, an expense
    head, optionally who was paid and their receipt number, and any GST on it
    (CGST + SGST, or IGST when the vendor is in another state). Numbered
    EX/<3-char code>/<FY4>/<NNNN>; a wrong one is voided, never edited.
    """

    home_kinds = DEALERSHIP_RECORD

    expense_no = models.CharField(max_length=24)
    status = models.CharField(
        max_length=20, choices=ExpenseStatus.choices, default=ExpenseStatus.RECORDED
    )
    expense_date = models.DateField(default=timezone.localdate)
    category = models.CharField(max_length=20, choices=ExpenseCategory.choices)

    vendor = models.ForeignKey(
        Vendor, on_delete=models.PROTECT, null=True, blank=True, related_name="expenses"
    )
    paid_to = models.CharField(max_length=255, blank=True, default="")
    vendor_gstin = models.CharField(max_length=20, blank=True, default="")
    reference_no = models.CharField(max_length=100, blank=True, default="")
    # The payment's own reference -- UTR / cheque no. / UPI ref (the owner,
    # 2026-12-15); `reference_no` is the receipt or invoice we got.
    transaction_ref = models.CharField(max_length=100, blank=True, default="")

    amount = models.DecimalField(max_digits=14, decimal_places=2)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    tax_mode = models.CharField(max_length=10, choices=TaxMode.choices, default=TaxMode.INTRA)
    cgst = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    sgst = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    igst = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=14, decimal_places=2)

    mode = models.CharField(max_length=20, choices=PaymentMode.choices, default=PaymentMode.CASH)
    paid_through = models.CharField(
        max_length=10, choices=PaidThrough.choices, default=PaidThrough.CASH
    )
    bank_account = models.ForeignKey(
        BankAccount, on_delete=models.PROTECT, null=True, blank=True, related_name="expenses"
    )

    notes = models.TextField(blank=True, default="")
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.TextField(blank=True, default="")

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "-expense_date", "-created_at"]),
            models.Index(fields=["territory_id", "category"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["expense_no"], name="uq_accounts_expense_no"),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="accounts_expense_amount_positive"
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(paid_through=PaidThrough.BANK, bank_account__isnull=False)
                    | (
                        ~models.Q(paid_through=PaidThrough.BANK)
                        & models.Q(bank_account__isnull=True)
                    )
                ),
                name="accounts_expense_bank_consistency",
            ),
        ]
        ordering = ["-expense_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.expense_no} ({self.status})"


# ---- Proof of payment (the owner, 2026-12-15) ---------------------------------
# A UTR receipt, a cheque scan, a bill photo: kept on the payment or expense, as
# Payments Received keeps them. Added when recording, or later from its panel.


class _Proof(TerritoryScopedModel):
    file_name = models.CharField(max_length=255, blank=True, default="")
    file_size = models.PositiveIntegerField(default=0)
    mime_type = models.CharField(max_length=100, blank=True, default="")

    class Meta:
        abstract = True
        ordering = ["created_at"]

    def __str__(self) -> str:
        return self.file_name or str(self.id)


class PaymentMadeAttachment(_Proof):
    home_follows = ("payment",)

    payment = models.ForeignKey(PaymentMade, on_delete=models.CASCADE, related_name="attachments")
    file = models.FileField(upload_to="accounts/payments_made/%Y/%m/")


class ExpenseAttachment(_Proof):
    home_follows = ("expense",)

    expense = models.ForeignKey(Expense, on_delete=models.CASCADE, related_name="attachments")
    file = models.FileField(upload_to="accounts/expenses/%Y/%m/")

