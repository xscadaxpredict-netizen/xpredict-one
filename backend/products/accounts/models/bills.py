"""
VENDORS' BILLS.
"""

from __future__ import annotations

from django.db import models
from django.utils import timezone

from products.shared.homes import DEALERSHIP_RECORD
from products.shared.models import ProductCatalog, PurchaseOrder, TaxMode, Vendor
from shared.base_models import TerritoryScopedModel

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
    # WHEN IT MUST BE PAID (the owner, 2026-12-19): the order's -- else the
    # vendor's -- credit days, copied when the bill is made; due = bill date +
    # credit days. Both may be changed on New Bill. "Overdue" is worked out
    # (due date passed, something still owed), never stored.
    credit_days = models.PositiveSmallIntegerField(default=0)
    due_date = models.DateField(null=True, blank=True)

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
        db_table = "accounts_bill"
        indexes = [
            models.Index(fields=["territory_id", "status", "due_date"]),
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
        db_table = "accounts_bill_line"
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
