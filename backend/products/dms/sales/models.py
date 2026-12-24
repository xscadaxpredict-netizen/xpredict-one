"""
What DMS Sales alone makes: Enquiry, Followup, Quotation, QuotationItem, TechnoCommercialDocument.
Customers, items, bank accounts and sales orders are shared (`products/shared/models`).

Every model that a dealer owns inherits ``TerritoryScopedModel``, which supplies
``territory_id`` and a default manager that filters by the caller's dealer.

Cross-database references (to users, territories) are **plain UUIDs**,
never a ForeignKey — the router refuses cross-database relations.

Generated columns (Django 5.0+ ``GeneratedField``) are used for computed
monetary totals so that the database, not application code, is the single
source of truth for amounts.  ``db_persist=True`` stores the value on disk
so MySQL can index it.
"""

from __future__ import annotations

import datetime

from django.db import models
from django.db.models import F, Value

from products.shared.dates import quote_today
from products.shared.homes import DEALERSHIP_RECORD
from products.shared.models import BankAccount, Contact, Customer, ProductCatalog, QuoteType
from shared.base_models import OwnedRecord, PeopleScopedManager, TerritoryScopedModel

# ============================================================================
# Enquiry
# ============================================================================

class EnquiryStatus(models.TextChoices):
    """
    WORKED OUT, NEVER SET BY HAND (the owner, 2026-11-28): `sync_enquiry_status()`
    reads the enquiry's quotes and sales orders after every quote / order action.

    Closed if it has a confirmed sales order; Lost if it has quotes and every one
    is rejected; Quoted if any quote is a draft or sent; Open otherwise.
    """

    OPEN = "OPEN", "Open"
    QUOTED = "QUOTED", "Quoted"
    CLOSED = "CLOSED", "Closed"
    LOST = "LOST", "Lost"


class EnquirySource(models.TextChoices):
    WALK_IN = "WALK_IN", "Walk-In"
    CALL = "CALL", "Call"
    WEB = "WEB", "Web"
    REFERRAL = "REFERRAL", "Referral"
    OTHER = "OTHER", "Other"


class Enquiry(TerritoryScopedModel, OwnedRecord):
    """
    A sales enquiry from a prospective or existing customer.

    ALWAYS FOR A CUSTOMER, and the customer holds the contact details (the
    owner, 2026-11-27, `dms_sales/0021`): contact person, phone, address and
    pincode live on `Customer` only -- and so does the NAME (`0022`): the
    enquiry shows its customer's current name, never a copy that goes stale.
    """

    home_kinds = DEALERSHIP_RECORD

    # AN ENQUIRY IS FOR A CUSTOMER (the owner, 2026-12-01; Zoho Inventory's kind),
    # and may name one of its contact persons (`contact`).
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name="enquiries",
    )
    # The person it came from. Quotes and orders use it, else the company's first.
    contact = models.ForeignKey(
        Contact,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="enquiries",
    )

    @property
    def the_contact(self) -> Contact | None:
        """The contact to reach: the one named, else the customer's primary."""
        if self.contact_id:
            return self.contact
        return self.customer.primary_contact if self.customer_id else None

    @property
    def party_name(self) -> str:
        """WHO IT IS FOR, by name: the customer's display name (2026-12-01)."""
        return self.customer.name if self.customer_id else ""

    # Who it is assigned to -- control-plane user UUID. NOTHING SETS IT YET (an
    # Assign action is still to come, `dms.enquiry.assign`); the people test
    # already reads it (C77).
    assigned_to_user_id = models.UUIDField(null=True, blank=True)

    source = models.CharField(
        max_length=20,
        choices=EnquirySource.choices,
        default=EnquirySource.OTHER,
    )
    status = models.CharField(
        max_length=20,
        choices=EnquiryStatus.choices,
        default=EnquiryStatus.OPEN,
    )
    remarks = models.TextField(blank=True, default="")

    # THE ENQUIRY'S OWN NUMBER, e.g. ENQ/DLM/26-27/0042: its territory's code,
    # the financial year and that territory's count (2026-11-26), assigned by
    # the server at creation and never changed. It tells a customer's several
    # enquiries apart (a name, a date or a remark can repeat). Unique across
    # the organisation, with no condition: MySQL does not enforce those.
    enquiry_no = models.CharField(max_length=30, editable=False)

    # NO confirmed_quote_id AND NO oc_number HERE (the owner, 2026-11-27, `0023`).
    # ONE ENQUIRY = ONE DEAL = ONE CONFIRMED SALES ORDER (2026-11-28): which quote
    # won is that quote's own status; the OC number is its sales order's.
    # `confirmed_quote` below works it out.

    # Agent / Referral fields
    agent_id = models.UUIDField(null=True, blank=True, db_index=True)
    agent_name = models.CharField(max_length=255, blank=True, default="")
    lead_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    lead_fee_status = models.CharField(max_length=20, default="NONE")

    # WHOSE IT IS (C72 piece 4, C77; the owner, 2026-11-27): its creator's and
    # its assignee's -- seen by them and everybody above either on DMS's chart,
    # inside the territory wall. Its quotes and its order follow it: Sales
    # reaches them only through a visible enquiry.
    people_fields = ("created_by_user_id", "assigned_to_user_id", "owner_user_id")
    objects = PeopleScopedManager()
    # After `objects`, so `objects` stays the default manager (see `Customer`).
    all_territories = models.Manager()

    class Meta:
        db_table = "dms_enquiry"
        verbose_name_plural = "enquiries"
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "-created_at"]),
        ]
        constraints = [
            # ORGANISATION-WIDE (2026-11-26): the number carries its territory's code
            # (ENQ/DLM/26-27/0001), so it is unique across every territory.
            models.UniqueConstraint(fields=["enquiry_no"], name="uq_enquiry_no"),
        ]

    @property
    def confirmed_quote(self) -> Quotation | None:
        """
        The quote this enquiry was won on: the one whose sales order is
        confirmed (a quote is CONFIRMED exactly then, 2026-11-28), Standard or AMC.

        Reads `quotations` through any prefetch (the enquiry lists prefetch it),
        so a list does not query once per enquiry. Services that have just
        changed a quote's status should read `Quotation.objects` instead.
        """
        if self.status != EnquiryStatus.CLOSED:
            return None
        return next(
            (quote for quote in self.quotations.all() if quote.status == QuotationStatus.CONFIRMED),
            None,
        )

    @property
    def total_lead_fee_paid(self) -> float:
        return float(sum((p.amount for p in self.lead_fee_payouts.all()), 0))

    @property
    def lead_fee_balance(self) -> float:
        return max(0.0, float(self.lead_fee) - self.total_lead_fee_paid)

    def __str__(self) -> str:
        return f"Enquiry: {self.enquiry_no}"


# ============================================================================
# Followup
# ============================================================================

class Followup(TerritoryScopedModel):
    """
    A follow-up entry on an enquiry.

    Frontend ref: Followup interface — remarks, next_followup_date,
    entered_date (which is created_at from BaseModel).
    """

    # Lives wherever its enquiry lives, whoever adds it.
    home_follows = ("enquiry",)

    enquiry = models.ForeignKey(
        Enquiry,
        on_delete=models.CASCADE,
        related_name="followups",
    )
    remarks = models.TextField(blank=True, default="")
    next_followup_date = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "dms_enquiry_followup"
        indexes = [
            models.Index(fields=["territory_id", "-created_at"]),
        ]
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Followup for {self.enquiry_id} on {self.next_followup_date}"


class QuotationStatus(models.TextChoices):
    """
    Draft -> Sent -> Confirmed / Rejected (the owner, 2026-11-28), moved only by
    the services' allowed-moves table. CONFIRMED is set by confirming the quote's
    sales order, never by the quote itself; voiding that order sends it back.

    REVISED (2026-11-30): a Sent or Rejected quote that has been REVISED -- a
    newer version replaced it. Read only for good: it is what the customer was
    sent, kept as they received it.
    """

    DRAFT = "DRAFT", "Draft"
    SENT = "SENT", "Sent"
    CONFIRMED = "CONFIRMED", "Confirmed"
    REJECTED = "REJECTED", "Rejected"
    REVISED = "REVISED", "Revised"


class QuoteValidity(models.IntegerChoices):
    """
    How long a sent quote holds (the owner, 2026-11-30, like Zoho's payment
    terms): Net 15 / 30 / 45 / 90 days from the day it is SENT.
    """

    NET_15 = 15, "Net 15"
    NET_30 = 30, "Net 30"
    NET_45 = 45, "Net 45"
    NET_90 = 90, "Net 90"


#: What each quote status may become. CONFIRMED <-> SENT only through its order.
#: REVISED (2026-11-30) is reached by Revise from Sent or Rejected and left by
#: nothing -- only deleting its revision brings it back (`_restore_revised`).
QUOTE_MOVES = {
    QuotationStatus.DRAFT: {QuotationStatus.SENT},
    QuotationStatus.SENT: {
        QuotationStatus.CONFIRMED,
        QuotationStatus.REJECTED,
        QuotationStatus.REVISED,
    },
    QuotationStatus.REJECTED: {QuotationStatus.SENT, QuotationStatus.REVISED},
    QuotationStatus.CONFIRMED: {QuotationStatus.SENT},
    QuotationStatus.REVISED: set(),
}


class Quotation(TerritoryScopedModel, OwnedRecord):
    """
    A price quotation, STANDARD or AMC, for a CUSTOMER -- made from an enquiry
    (then its reference is the enquiry's number) or ON ITS OWN, with no enquiry
    (the owner, 2026-12-02, Zoho's way; then its reference is whatever was
    typed). Converted into a sales order.

    Schema review #08: ``territory_id`` handles scoping. Snapshot fields
    (from_*, to_*) lock the printed address at creation time so the
    quote PDF never silently reprints with new data.

    Frontend ref: Quotation interface — title, quote_no, type, amc_type,
    service_interval, status, from_details, to_details, selected_bank_id,
    items, terms.
    """

    # Its history, and what its status may become (`move_status()`).
    history_document = "QUOTATION"
    status_moves = QUOTE_MOVES

    # Lives wherever its enquiry lives; a quote with no enquiry, wherever its
    # customer lives (the first parent that is set wins).
    home_follows = ("enquiry", "customer")

    # THE ENQUIRY IT WAS MADE FROM, IF ANY (optional since 2026-12-02). A quote
    # is tied to an enquiry only by being made from it -- "Create quote" on the
    # enquiry -- never attached afterwards. PROTECT: `delete_enquiry()` deletes
    # its quotes first.
    enquiry = models.ForeignKey(
        Enquiry,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="quotations",
    )
    # WHO THE QUOTE IS FOR (2026-12-02): the enquiry's customer when made from
    # one (kept in step when the enquiry's customer changes), else picked on the
    # form. One of its contact persons, optionally.
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name="quotations",
    )
    contact = models.ForeignKey(
        Contact,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="quotations",
    )
    bank_account = models.ForeignKey(
        BankAccount,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="quotations",
    )

    title = models.CharField(max_length=255)
    quote_no = models.CharField(max_length=50)

    # WHAT THE QUOTE IS FOR, AS A NUMBER: its enquiry's (the owner,
    # 2026-11-28), set by the service every time the quote is saved; on a quote
    # with no enquiry, whatever the person typed, or nothing (2026-12-02). The
    # OC number is its sales order's (`SalesOrder.order_no`), not the quote's.
    reference_no = models.CharField(max_length=50, null=True, blank=True)  # noqa: DJ001 -- NULL = none (the owner)

    quote_type = models.CharField(
        max_length=10,
        choices=QuoteType.choices,
        default=QuoteType.STANDARD,
    )
    # AN AMC QUOTE'S TYPE (Q123, the owner 2026-12-19): one of the
    # organisation's own (Masters -> AMC Types; was a fixed Comprehensive /
    # Non-Comprehensive). `amc_type` is its NAME AS THE QUOTE WAS SAVED, so
    # renaming the type never changes a quote the customer holds. The id is a
    # plain UUID: the types are another module's (`products.dms.amc_types`).
    # NULL beside a name: written before, and no type has that name now.
    amc_type = models.CharField(max_length=100, blank=True, default="")
    amc_type_id = models.UUIDField(null=True, blank=True, db_index=True)
    service_interval = models.CharField(max_length=50, blank=True, default="")

    status = models.CharField(
        max_length=20,
        choices=QuotationStatus.choices,
        default=QuotationStatus.DRAFT,
    )

    # REVISIONS (the owner, 2026-11-30). A sent quote is never edited: Revise
    # copies it into a new draft -- same enquiry, number + "-R1", "-R2" -- and
    # the old one becomes Revised. `revised_from` is the version this one
    # replaced (empty on an original); one revision per quote (constraint), so
    # the versions are a single line and only the last is live. PROTECT: an
    # earlier version is never deleted from under its revision.
    revised_from = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="revisions",
    )
    revision_no = models.PositiveSmallIntegerField(default=0)
    # Why it was revised (required by Revise); empty on an original.
    revision_reason = models.TextField(blank=True, default="")

    # ---- "From" snapshot (dealer details at time of quote) ----
    from_company_name = models.CharField(max_length=255, blank=True, default="")
    from_contact_person = models.CharField(max_length=255, blank=True, default="")
    from_phone = models.CharField(max_length=20, blank=True, default="")
    from_email = models.EmailField(blank=True, default="")
    from_address = models.TextField(blank=True, default="")
    from_state = models.CharField(max_length=100, blank=True, default="")
    from_gst = models.CharField(max_length=20, blank=True, default="")
    from_pan = models.CharField(max_length=15, blank=True, default="")

    # ---- "To" snapshot (customer details at time of quote) ----
    to_company_name = models.CharField(max_length=255, blank=True, default="")
    to_contact_person = models.CharField(max_length=255, blank=True, default="")
    to_phone = models.CharField(max_length=20, blank=True, default="")
    to_email = models.EmailField(blank=True, default="")
    to_address = models.TextField(blank=True, default="")
    to_state = models.CharField(max_length=100, blank=True, default="")
    to_gst = models.CharField(max_length=20, blank=True, default="")
    to_pan = models.CharField(max_length=15, blank=True, default="")

    terms = models.TextField(blank=True, default="")

    # VALIDITY (the owner, 2026-11-30). The quote's term (Net 15/30/45/90) is
    # chosen on the form; when it is SENT, `sent_on` (India's date) and
    # `valid_until` (sent_on + the term, its last valid day) are stored and
    # never change -- a revision gets its own when it is sent. "EXPIRED" is
    # NOT stored: a Sent quote is expired once India's today is after
    # `valid_until` (`is_expired`), worked out on the server every time, so it
    # can never go stale. A draft has neither date.
    validity_days = models.PositiveSmallIntegerField(
        choices=QuoteValidity.choices, default=QuoteValidity.NET_30
    )
    sent_on = models.DateField(null=True, blank=True)
    valid_until = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")

    # Agent & Deal Commission fields (Internal Only — completely hidden on Customer PDF)
    agent_id = models.UUIDField(null=True, blank=True, db_index=True)
    agent_name = models.CharField(max_length=255, blank=True, default="")
    commission_type = models.CharField(max_length=20, default="PERCENTAGE")
    commission_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    commission_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    commission_status = models.CharField(max_length=20, default="NONE")

    class Meta:
        db_table = "dms_quotation"
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "quote_type"]),
            models.Index(fields=["territory_id", "-created_at"]),
        ]
        constraints = [
            # ORGANISATION-WIDE (2026-11-26): QT/DLM/26-27/0001 carries its code.
            models.UniqueConstraint(fields=["quote_no"], name="uq_quotation_quote_no"),
            # ONE REVISION PER QUOTE: the versions are a line, never a tree.
            # (NULL on originals; MySQL lets a unique column hold many NULLs.)
            models.UniqueConstraint(fields=["revised_from"], name="uq_quotation_one_revision"),
        ]

    def save(self, *args, **kwargs):
        # A QUOTE OF AN ENQUIRY IS FOR THE ENQUIRY'S CUSTOMER (2026-12-02): when
        # none is given, it is taken from the enquiry (and so is the contact).
        if self.customer_id is None and self.enquiry_id is not None:
            self.customer_id = self.enquiry.customer_id
            if self.contact_id is None:
                self.contact_id = self.enquiry.contact_id
        super().save(*args, **kwargs)

    def days_left(self, today: datetime.date | None = None) -> int | None:
        """
        Days until a SENT quote expires: 0 on its last valid day, negative once
        expired. None for any other status -- only a sent quote can expire.
        """
        if self.status != QuotationStatus.SENT or self.valid_until is None:
            return None
        return (self.valid_until - (today or quote_today())).days

    @property
    def is_expired(self) -> bool:
        left = self.days_left()
        return left is not None and left < 0

    @property
    def total_commission_paid(self) -> float:
        return float(sum((p.amount for p in self.payouts.all()), 0))

    @property
    def commission_balance(self) -> float:
        return max(0.0, float(self.commission_amount) - self.total_commission_paid)

    def __str__(self) -> str:
        return f"{self.quote_no} — {self.title}"


# ============================================================================
# QuotationItem
# ============================================================================

class QuotationItem(TerritoryScopedModel):
    """
    A line item on a quotation — snapshots the product's price at quote time.

    Schema review #01: every table carries its own ``territory_id``.
    Schema review — "quotation_item snapshots the product": description,
    hsn_code, base_price, margin, gst_rate are all locked at creation.

    Frontend ref: QuotationItem interface — product_id, description, hsn,
    base_price, margin, gst_rate, quantity.
    """

    # Lives wherever its quotation lives.
    home_follows = ("quotation",)

    quotation = models.ForeignKey(
        Quotation,
        on_delete=models.CASCADE,
        related_name="items",
    )
    # Nullable FK back to catalog for reporting; never used for live pricing.
    product = models.ForeignKey(
        ProductCatalog,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="quotation_items",
    )

    # Snapshot fields — locked at creation time.
    # THE ITEM'S NAME as the line was written (2026-12-02), set by the server
    # from the picked item; blank on a custom line. The DESCRIPTION is optional
    # beside it (the owner, 2026-12-02); a line has an item or a description.
    item_name = models.CharField(max_length=255, blank=True, default="")
    description = models.CharField(max_length=500, blank=True, default="")
    hsn_code = models.CharField(max_length=20, blank=True, default="")
    # The item's unit when the line was written (2026-11-27); blank on older lines.
    unit = models.CharField(max_length=20, blank=True, default="")
    locked_base_price = models.DecimalField(max_digits=12, decimal_places=2)
    locked_margin = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    locked_gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=18)
    quantity = models.PositiveIntegerField(default=1)

    # Generated columns — computed by the database, not application code.
    # taxable_amount = quantity * base_price * (1 + margin/100)
    taxable_amount = models.GeneratedField(
        expression=F("quantity") * F("locked_base_price") * (
            Value(1) + F("locked_margin") / Value(100)
        ),
        output_field=models.DecimalField(max_digits=14, decimal_places=2),
        db_persist=True,
    )
    # gst_amount = taxable_amount * gst_rate/100
    gst_amount = models.GeneratedField(
        expression=(
            F("quantity") * F("locked_base_price") * (
                Value(1) + F("locked_margin") / Value(100)
            ) * F("locked_gst_rate") / Value(100)
        ),
        output_field=models.DecimalField(max_digits=14, decimal_places=2),
        db_persist=True,
    )
    # total_amount = taxable + gst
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
        db_table = "dms_quotation_line"
        indexes = [
            models.Index(fields=["territory_id", "quotation_id"]),
        ]
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.description} x{self.quantity}"


# ============================================================================
# TechnoCommercialDocument
# ============================================================================

class TechnoCommercialDocument(TerritoryScopedModel, OwnedRecord):
    """
    Techno-commercial documents uploaded and managed in the DMS Sales module.

    FOR A CUSTOMER, AND MAYBE ONE OF ITS QUOTATIONS (the owner, 2026-12-24); neither is a
    general document. With a quotation, `customer` is always the quotation's.
    """

    # Filed where its customer is; a general one where its author works.
    home_kinds = DEALERSHIP_RECORD

    title = models.CharField(max_length=255)
    file = models.FileField(upload_to="sales/techno_commercial/%Y/%m/")
    file_name = models.CharField(max_length=255, blank=True, default="")
    file_size = models.CharField(max_length=50, blank=True, default="")
    mime_type = models.CharField(max_length=100, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    customer = models.ForeignKey(
        "shared.Customer",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="techno_commercial_documents",
    )
    # Only on documents from before `customer`: the confirmed site picked, or a typed name.
    site = models.ForeignKey(
        "shared.ConfirmedSite",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="techno_commercial_documents",
    )
    site_name = models.CharField(max_length=255, blank=True, default="")
    quotation = models.ForeignKey(
        "Quotation",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="techno_commercial_documents",
    )
    # The quotation's number, kept when the quotation is deleted (or typed, before 2026-12-24).
    quote_number = models.CharField(max_length=100, blank=True, default="")

    class Meta:
        db_table = "dms_techno_commercial"
        indexes = [
            models.Index(fields=["territory_id", "-created_at"]),
            models.Index(fields=["territory_id", "site"]),
        ]

    def __str__(self) -> str:
        return self.title
