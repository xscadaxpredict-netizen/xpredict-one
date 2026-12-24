"""
SALES ORDERS, their lines, the customer's site a confirmed one makes, and the history of every
status change -- shared: made in DMS and Accounts, packed in Inventory, invoiced in Accounts.

An order may come from a DMS quotation and its enquiry; those stay DMS's, so they are named here
by string only (`dms_sales.Quotation`) and this module imports nothing from DMS.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import models
from django.db.models import F, Value
from django.utils import timezone

from products.shared.models.customers import Customer, PaymentTerms
from products.shared.models.items import ProductCatalog
from products.shared.source import SourceAppRecord
from shared.base_models import OwnedRecord, TerritoryScopedModel

if TYPE_CHECKING:
    from products.dms.sales.models import Quotation

# ============================================================================
# What is sold: goods and work once, or an AMC
# ============================================================================


class QuoteType(models.TextChoices):
    """
    STANDARD or AMC (the owner, 2026-11-27, `0024`). STANDARD was NORMAL; the
    old SPARES quotes became STANDARD (spare PARTS are still a product type).
    """

    STANDARD = "STANDARD", "Standard"
    AMC = "AMC", "AMC"


# ============================================================================
# ConfirmedSite
# ============================================================================

class ConfirmedSite(TerritoryScopedModel):
    """
    THE SITE: a confirmed installation -- site services, complaints and store
    orders point to it.

    SEPARATE FROM THE ORDER since 2026-11-28 (recommendation E): the order is a
    `SalesOrder`. A confirmed STANDARD sales order makes its enquiry's site; an
    AMC sales order covers one of the customer's sites, or makes one for its own
    enquiry (a machine sold elsewhere). Either way exactly one enquiry's order
    makes a site, so the one-to-one with the enquiry holds and its customer is
    that enquiry's. `oc_number` is the number of the order that made it.
    """

    # Made in whichever app its enquiry was (`products/shared/source.py`).
    source_follows = "enquiry"

    # Lives wherever the enquiry it confirms lives.
    home_follows = ("enquiry",)

    enquiry = models.OneToOneField(
        "dms_sales.Enquiry",
        on_delete=models.PROTECT,
        related_name="confirmed_site",
    )

    @property
    def customer(self) -> Customer | None:
        """The enquiry's customer (a won enquiry's customer cannot change)."""
        return self.enquiry.customer

    @property
    def site_quotes(self) -> list[Quotation]:
        """
        Every quote this site answers to: its own enquiry's, plus the AMC quotes
        of confirmed AMC orders on it from OTHER enquiries -- a renewal is a new
        enquiry (2026-11-28), so it is not among the site's enquiry's quotes.
        Reads through prefetches when the site list made them.
        """
        own = list(self.enquiry.quotations.all())
        seen = {quote.id for quote in own}
        renewals = [
            order.quotation
            for order in self.sales_orders.all()
            if order.status in WON_ORDER_STATUSES
            and order.order_type == QuoteType.AMC
            and order.quotation_id not in seen
        ]
        return own + renewals

    @property
    def confirmed_quote(self) -> Quotation | None:
        """The quote whose sales order made this site."""
        return self.enquiry.confirmed_quote

    site_name = models.CharField(max_length=255, blank=True, default="")
    address = models.TextField(blank=True, default="")
    pincode = models.CharField(max_length=10, blank=True, default="")
    city = models.CharField(max_length=100, blank=True, default="")
    state = models.CharField(max_length=100, blank=True, default="")

    oc_number = models.CharField(max_length=50, blank=True, default="")
    installation_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "shared_customer_site"
        indexes = [
            models.Index(fields=["territory_id", "is_active"]),
            models.Index(fields=["territory_id", "-created_at"]),
        ]
        constraints = [
            # ORGANISATION-WIDE (2026-11-26): OC/DLM/26-27/0001 carries its code.
            # Conditional, so MySQL does not enforce it -- the generator does.
            models.UniqueConstraint(
                fields=["oc_number"],
                name="uq_site_oc_number",
                condition=~models.Q(oc_number=""),
            ),
        ]

    def __str__(self) -> str:
        return f"Site: {self.site_name or self.enquiry.party_name} ({self.oc_number})"


# ============================================================================
# SalesOrder -- the CO (the owner, 2026-11-28)
# ============================================================================


class SalesOrderStatus(models.TextChoices):
    """
    Draft -> Confirmed -> Invoiced -> Void (the owner, 2026-11-28; Invoiced
    2026-11-30). INVOICED is set only by issuing the order's invoice and undone
    by voiding it (one invoice per order). PAID comes with Payments Received and
    is not a choice until then: a status nothing can set would only look built.
    """

    DRAFT = "DRAFT", "Draft"
    CONFIRMED = "CONFIRMED", "Confirmed"
    INVOICED = "INVOICED", "Invoiced"
    PARTIALLY_PAID = "PARTIALLY_PAID", "Partially paid"
    PAID = "PAID", "Paid"
    VOID = "VOID", "Void"


#: An order that was WON: confirmed, and anything after it. Wherever the code
#: asked "is it confirmed?" it means this -- an invoiced or paid order is still
#: a confirmed sale (its site, its closed enquiry, its AMC period).
WON_ORDER_STATUSES = (
    SalesOrderStatus.CONFIRMED,
    SalesOrderStatus.INVOICED,
    SalesOrderStatus.PARTIALLY_PAID,
    SalesOrderStatus.PAID,
)

#: Statuses of an order that still counts: one per enquiry and per quote.
LIVE_ORDER_STATUSES = (SalesOrderStatus.DRAFT, *WON_ORDER_STATUSES)


#: What each sales order status may become. Void is the end. INVOICED only
#: by issuing its invoice, and back to CONFIRMED only by voiding it (2026-11-30).
ORDER_MOVES = {
    SalesOrderStatus.DRAFT: {SalesOrderStatus.CONFIRMED},
    SalesOrderStatus.CONFIRMED: {SalesOrderStatus.VOID, SalesOrderStatus.INVOICED},
    SalesOrderStatus.INVOICED: {
        SalesOrderStatus.CONFIRMED,
        SalesOrderStatus.PARTIALLY_PAID,
        SalesOrderStatus.PAID,
    },
    SalesOrderStatus.PARTIALLY_PAID: {SalesOrderStatus.INVOICED, SalesOrderStatus.PAID},
    SalesOrderStatus.PAID: {SalesOrderStatus.INVOICED, SalesOrderStatus.PARTIALLY_PAID},
    SalesOrderStatus.VOID: set(),
}


class SalesOrder(TerritoryScopedModel, OwnedRecord, SourceAppRecord):
    """
    A SALES ORDER, Zoho's kind: the formal order confirmation (OC) made from a
    sent quote (the owner, 2026-11-28).

    Convert to sales order makes a DRAFT, copying the quote's customer, lines
    and terms; the draft can be edited; Confirm makes it CONFIRMED, confirms its
    quote and closes its enquiry, in one transaction; Void undoes a confirmed
    order while nothing hangs off it. ONE LIVE ORDER PER ENQUIRY AND PER QUOTE --
    the services enforce it under a lock on the enquiry (MySQL has no partial
    unique index, and a voided order stays on record beside its replacement).

    A confirmed order of an enquiry always has its site (a database check): a
    STANDARD order makes its enquiry's; an AMC covers one of the customer's,
    between `amc_start` and `amc_end`, never overlapping another confirmed AMC.

    MADE FROM A QUOTE WITH NO ENQUIRY (the owner, 2026-12-02): it has no
    enquiry either; it is for the quote's customer and lives where they live.

    A DIRECT ORDER (the owner, 2026-12-02): made on Sales Orders with no quote
    and no enquiry, for a customer picked on it, with a reference typed freely.
    An enquiry and a quote are tied to an order only by CONVERTING the quote
    (one live order per enquiry and per quote, as before).
    A standard one makes no site (sites belong to the old Site Services, which
    Assets replace); an AMC one must cover one of the customer's sites.
    """

    # Its history, and what its status may become (`move_status()`).
    history_document = "SALES_ORDER"
    status_moves = ORDER_MOVES

    # Lives wherever its enquiry lives -- or, with none, its customer.
    home_follows = ("enquiry", "customer")

    enquiry = models.ForeignKey(
        "dms_sales.Enquiry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="sales_orders",
    )
    # WHO THE ORDER IS FOR (2026-12-02): its quote's customer.
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, related_name="sales_orders"
    )
    # The quote it was converted from; none on a DIRECT order (2026-12-02).
    quotation = models.ForeignKey(
        "dms_sales.Quotation",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="sales_orders",
    )
    # A direct order's own reference, typed freely (2026-12-02); an order from a
    # quote is referred to by its quote and enquiry instead.
    reference_no = models.CharField(max_length=50, blank=True, default="")
    site = models.ForeignKey(
        ConfirmedSite,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="sales_orders",
    )

    # OC/<code>/<FY>/<NNNN>, given when the draft is made (as Zoho does) and
    # never changed; one series with the sites' older numbers.
    order_no = models.CharField(max_length=50)
    order_type = models.CharField(max_length=10, choices=QuoteType.choices)
    status = models.CharField(
        max_length=20, choices=SalesOrderStatus.choices, default=SalesOrderStatus.DRAFT
    )
    order_date = models.DateField(default=timezone.localdate)
    expected_date = models.DateField(null=True, blank=True)  # delivery / installation

    # FROM -- who sells, as the order was written (2026-12-02, laid out as a
    # quote's "From"): copied from its quote, or on a direct order from the
    # territory it lives at; editable while a draft.
    from_company_name = models.CharField(max_length=255, blank=True, default="")
    from_address = models.TextField(blank=True, default="")
    from_phone = models.CharField(max_length=20, blank=True, default="")
    from_email = models.EmailField(blank=True, default="")
    from_state = models.CharField(max_length=100, blank=True, default="")
    from_gst = models.CharField(max_length=20, blank=True, default="")
    from_pan = models.CharField(max_length=15, blank=True, default="")

    # TO -- the customer as the order was written (copied from the quote).
    customer_name = models.CharField(max_length=255, blank=True, default="")
    contact_person = models.CharField(max_length=255, blank=True, default="")
    phone = models.CharField(max_length=20, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    gst = models.CharField(max_length=20, blank=True, default="")
    # The customer's PAN and place of supply, as a quote's "To" has them (2026-12-02).
    pan = models.CharField(max_length=15, blank=True, default="")
    place_of_supply = models.CharField(max_length=100, blank=True, default="")
    billing_address = models.TextField(blank=True, default="")
    shipping_address = models.TextField(blank=True, default="")
    shipping_pincode = models.CharField(max_length=10, blank=True, default="")

    # AMC orders only.
    # The type's name as written, and which one it is -- as on `Quotation`.
    amc_type = models.CharField(max_length=100, blank=True, default="")
    amc_type_id = models.UUIDField(null=True, blank=True, db_index=True)
    service_interval = models.CharField(max_length=50, blank=True, default="")
    amc_start = models.DateField(null=True, blank=True)
    amc_end = models.DateField(null=True, blank=True)

    terms = models.TextField(blank=True, default="")
    notes = models.TextField(blank=True, default="")
    # PAYMENT TERMS, COPIED (the owner, 2026-12-01): the customer's when the
    # order is made; editable on the draft for this order only, never back
    # onto the customer.
    payment_terms = models.CharField(
        max_length=16, choices=PaymentTerms.choices, blank=True, default=""
    )

    confirmed_at = models.DateTimeField(null=True, blank=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.TextField(blank=True, default="")

    class Meta:
        db_table = "shared_sales_order"
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "-created_at"]),
            # One app's orders, newest first (2026-12-24).
            models.Index(fields=["territory_id", "source_app", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["order_no"], name="uq_sales_order_no"),
            # A confirmed order of an enquiry has its site (one with no
            # enquiry, 2026-12-02, need not: a standard one makes none).
            models.CheckConstraint(
                condition=(
                    ~models.Q(status__in=WON_ORDER_STATUSES)
                    | models.Q(site__isnull=False)
                    | models.Q(enquiry__isnull=True)
                ),
                name="sales_order_confirmed_has_site",
            ),
            # A standard order has no contract period; a confirmed AMC has one
            # that does not end before it starts.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        order_type=QuoteType.STANDARD, amc_start__isnull=True, amc_end__isnull=True
                    )
                    | models.Q(order_type=QuoteType.AMC, status=SalesOrderStatus.DRAFT)
                    | models.Q(
                        order_type=QuoteType.AMC,
                        amc_start__isnull=False,
                        amc_end__isnull=False,
                        amc_end__gte=F("amc_start"),
                    )
                ),
                name="sales_order_amc_period",
            ),
        ]

    def save(self, *args, **kwargs):
        # An order of an enquiry is for the enquiry's customer when none is given.
        if self.customer_id is None and self.enquiry_id is not None:
            self.customer_id = self.enquiry.customer_id
        super().save(*args, **kwargs)

    @property
    def amount(self) -> float:
        return float(sum((item.total_amount for item in self.items.all()), 0))

    def __str__(self) -> str:
        return f"{self.order_no} ({self.status})"


class SalesOrderItem(TerritoryScopedModel):
    """A line on a sales order, copied from its quote and editable while a draft."""

    # Made in whichever app its sales order was (`products/shared/source.py`).
    source_follows = "sales_order"

    home_follows = ("sales_order",)

    sales_order = models.ForeignKey(SalesOrder, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        ProductCatalog,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sales_order_items",
    )
    # As on a quote's line (2026-12-02): the item's name, then an optional description.
    item_name = models.CharField(max_length=255, blank=True, default="")
    description = models.CharField(max_length=500, blank=True, default="")
    hsn_code = models.CharField(max_length=20, blank=True, default="")
    unit = models.CharField(max_length=20, blank=True, default="")
    locked_base_price = models.DecimalField(max_digits=12, decimal_places=2)
    locked_margin = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    locked_gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=18)
    quantity = models.PositiveIntegerField(default=1)

    # Computed by the database, as on a quotation's lines.
    taxable_amount = models.GeneratedField(
        expression=F("quantity") * F("locked_base_price") * (
            Value(1) + F("locked_margin") / Value(100)
        ),
        output_field=models.DecimalField(max_digits=14, decimal_places=2),
        db_persist=True,
    )
    gst_amount = models.GeneratedField(
        expression=(
            F("quantity") * F("locked_base_price") * (
                Value(1) + F("locked_margin") / Value(100)
            ) * F("locked_gst_rate") / Value(100)
        ),
        output_field=models.DecimalField(max_digits=14, decimal_places=2),
        db_persist=True,
    )
    total_amount = models.GeneratedField(
        expression=(
            F("quantity") * F("locked_base_price") * (
                Value(1) + F("locked_margin") / Value(100)
            ) * (Value(1) + F("locked_gst_rate") / Value(100))
        ),
        output_field=models.DecimalField(max_digits=14, decimal_places=2),
        db_persist=True,
    )

    class Meta:
        db_table = "shared_sales_order_line"
        indexes = [models.Index(fields=["territory_id", "sales_order_id"])]
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.description} x{self.quantity}"


class SalesDocument(models.TextChoices):
    ENQUIRY = "ENQUIRY", "Enquiry"
    QUOTATION = "QUOTATION", "Quotation"
    SALES_ORDER = "SALES_ORDER", "Sales order"
    INVOICE = "INVOICE", "Invoice"
    PAYMENT = "PAYMENT", "Payment"


class SalesStatusChange(TerritoryScopedModel, SourceAppRecord):
    """
    THE HISTORY OF EVERY STATUS CHANGE (the owner, 2026-11-28): which document,
    from what to what, who (`created_by_user_id`), when and why. Written only by
    the services' status moves. A document made from an enquiry hangs its history
    off that enquiry and lives where it does; one with no enquiry (a quote made
    on its own, 2026-12-02) off its customer.
    """

    home_follows = ("enquiry", "customer")

    enquiry = models.ForeignKey(
        "dms_sales.Enquiry",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="status_changes",
    )
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, null=True, blank=True, related_name="status_changes"
    )
    document = models.CharField(max_length=20, choices=SalesDocument.choices)
    document_id = models.UUIDField()
    from_status = models.CharField(max_length=20, blank=True, default="")
    to_status = models.CharField(max_length=20)
    reason = models.TextField(blank=True, default="")

    class Meta:
        db_table = "shared_sales_history"
        indexes = [models.Index(fields=["territory_id", "document_id"])]
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.document} {self.from_status} -> {self.to_status}"
