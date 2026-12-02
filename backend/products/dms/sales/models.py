"""
Sales models: Company, BankAccount, Enquiry, Followup,
ProductCatalog, ProductSpec, Quotation, QuotationItem, ConfirmedSite.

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
from zoneinfo import ZoneInfo

from django.db import models
from django.db.models import F, Value
from django.utils import timezone

from products.dms.homes import DEALERSHIP_RECORD
from shared.base_models import (
    NOT_SET,
    BaseModel,
    PeopleScopedManager,
    TerritoryScopedManager,
    TerritoryScopedModel,
    TerritoryScopeMissingError,
    allowed_territories,
)

# ============================================================================
# Company -- the customer -- and its Contacts
# ============================================================================

#: The parts of an address, Zoho's block (the owner, 2026-11-30). A company has
#: a billing and a shipping one: `billing_<part>` and `shipping_<part>`.
ADDRESS_PARTS = ("street1", "street2", "city", "state", "zip_code", "country")


class Company(TerritoryScopedModel):
    """
    A CUSTOMER IS A COMPANY WITH CONTACTS (the owner, 2026-11-30; was
    `Company`, `dms_sales/0031`). Screens still say "Customer", as Zoho does.

    Its name (the only required field), email, and a billing and a shipping
    address (Street 1, Street 2, City, State, Zip Code, Country). The people to
    talk to are its `contacts`; an enquiry may name one of them.
    """

    # Filed at the territory of the enquiry it is made with.
    home_kinds = DEALERSHIP_RECORD

    name = models.CharField(max_length=255)
    email = models.EmailField(blank=True, default="")
    # THE CUSTOMER'S GSTIN (the owner, 2026-11-30): a tax invoice copies it, and
    # with none the invoice is to an unregistered buyer (B2C). Optional; if
    # missing when an invoice is issued, the issue screen asks and saves it here.
    gstin = models.CharField(max_length=15, blank=True, default="")

    billing_street1 = models.CharField(max_length=255, blank=True, default="")
    billing_street2 = models.CharField(max_length=255, blank=True, default="")
    billing_city = models.CharField(max_length=100, blank=True, default="")
    billing_state = models.CharField(max_length=100, blank=True, default="")
    billing_zip_code = models.CharField(max_length=20, blank=True, default="")
    billing_country = models.CharField(max_length=100, blank=True, default="")

    shipping_street1 = models.CharField(max_length=255, blank=True, default="")
    shipping_street2 = models.CharField(max_length=255, blank=True, default="")
    shipping_city = models.CharField(max_length=100, blank=True, default="")
    shipping_state = models.CharField(max_length=100, blank=True, default="")
    shipping_zip_code = models.CharField(max_length=20, blank=True, default="")
    shipping_country = models.CharField(max_length=100, blank=True, default="")

    # WHOSE IT IS (C72 piece 4, the owner, 2026-11-27): its creator's. Seen by
    # them and everybody above them on DMS's chart, inside the territory wall.
    people_fields = ("created_by_user_id",)
    objects = PeopleScopedManager()
    # Redeclared AFTER `objects` so `objects` stays the default manager (Django
    # picks the first one declared, and the inherited one would come first).
    all_territories = models.Manager()

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "name"]),
            models.Index(fields=["territory_id", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["territory_id", "name"],
                name="uq_customer_unit_name",
            ),
        ]

    def address(self, kind: str) -> str:
        """The `billing` or `shipping` address as lines, empty parts left out."""
        parts = [getattr(self, f"{kind}_{part}") for part in ADDRESS_PARTS]
        street = ", ".join(p for p in parts[:2] if p)
        place = " ".join(p for p in (parts[2], parts[4]) if p)
        return "\n".join(p for p in (street, place, ", ".join(x for x in parts[3:6:2] if x)) if p)

    @property
    def first_contact(self) -> Contact | None:
        """Its oldest contact: who to reach when no other is named. Uses a prefetch."""
        return min(self.contacts.all(), key=lambda c: c.created_at, default=None)

    def __str__(self) -> str:
        return self.name


class Contact(TerritoryScopedModel):
    """
    A PERSON (the owner, 2026-11-30): name (required), email and phone -- the
    minimal set the owner chose. Its own record, as in Zoho: made on Sales ->
    Contacts and ATTACHED to a company by picking one; the company is optional
    and may change. An enquiry may be for a contact alone.

    Filed where its creator files records and seen like a company is (its
    creator and those above them on DMS's chart, inside the territory wall).
    """

    home_kinds = DEALERSHIP_RECORD

    company = models.ForeignKey(
        Company,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="contacts",
    )
    name = models.CharField(max_length=255)
    email = models.EmailField(blank=True, default="")
    phone = models.CharField(max_length=20, blank=True, default="")

    people_fields = ("created_by_user_id",)
    objects = PeopleScopedManager()
    # After `objects`, so `objects` stays the default manager (see `Company`).
    all_territories = models.Manager()

    class Meta:
        indexes = [models.Index(fields=["territory_id", "company_id"])]
        ordering = ["created_at"]

    def __str__(self) -> str:
        return self.name


# ============================================================================
# BankAccount
# ============================================================================

class BankAccount(BaseModel):
    """
    Bank account shown on quotation PDFs.
    If territory_id is NULL, it is an Organization HQ bank account.
    If territory_id is set, it is a dealer-specific bank account.

    Frontend ref: BankAccount interface — bank_name, account_no, ifsc_code.
    """

    territory_id = models.UUIDField(null=True, blank=True, db_index=True)
    bank_name = models.CharField(max_length=255)
    account_no = models.CharField(max_length=30)
    ifsc_code = models.CharField(max_length=15)
    branch_name = models.CharField(max_length=255, blank=True, default="")
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    objects = TerritoryScopedManager()
    all_territories = models.Manager()

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "is_default"]),
            models.Index(fields=["territory_id", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"{self.bank_name} — {self.account_no}"

    @property
    def is_org_bank(self) -> bool:
        return self.territory_id is None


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


class Enquiry(TerritoryScopedModel):
    """
    A sales enquiry from a prospective or existing customer.

    ALWAYS FOR A CUSTOMER, and the customer holds the contact details (the
    owner, 2026-11-27, `dms_sales/0021`): contact person, phone, address and
    pincode live on `Company` only -- and so does the NAME (`0022`): the
    enquiry shows its customer's current name, never a copy that goes stale.
    """

    home_kinds = DEALERSHIP_RECORD

    # The customer is a COMPANY (2026-11-30); the field keeps the screen's word.
    # AN ENQUIRY IS FOR A COMPANY, A CONTACT, OR BOTH (the owner, 2026-11-30): at
    # least one, the services check; with both, the contact is the company's.
    customer = models.ForeignKey(
        Company,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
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
        """The contact to reach: the one named, else the company's first."""
        if self.contact_id:
            return self.contact
        return self.customer.first_contact if self.customer_id else None

    @property
    def party_name(self) -> str:
        """WHO IT IS FOR, by name: the company's, else the contact's (2026-11-30)."""
        if self.customer_id:
            return self.customer.name
        return self.contact.name if self.contact_id else ""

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
    lead_fee_payment_ref = models.CharField(max_length=100, blank=True, default="")
    lead_fee_paid_at = models.DateTimeField(null=True, blank=True)

    # WHOSE IT IS (C72 piece 4, C77; the owner, 2026-11-27): its creator's and
    # its assignee's -- seen by them and everybody above either on DMS's chart,
    # inside the territory wall. Its quotes and its order follow it: Sales
    # reaches them only through a visible enquiry.
    people_fields = ("created_by_user_id", "assigned_to_user_id")
    objects = PeopleScopedManager()
    # After `objects`, so `objects` stays the default manager (see `Company`).
    all_territories = models.Manager()

    class Meta:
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
        indexes = [
            models.Index(fields=["territory_id", "-created_at"]),
        ]
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Followup for {self.enquiry_id} on {self.next_followup_date}"


# ============================================================================
# ProductCatalog
# ============================================================================

class ItemType(models.TextChoices):
    """Goods or a service (Zoho's split; decides HSN vs SAC on screen)."""

    GOODS = "GOODS", "Goods"
    SERVICE = "SERVICE", "Service"


#: The units an item is sold in (Items, 2026-11-27). A list, so quotes and
#: reports read the same words; add one here when a customer needs it.
ITEM_UNITS = ("nos", "set", "kg", "litre", "metre", "hour", "visit", "year")


class ProductCatalogManager(models.Manager):
    """
    Items' sharing default (2026-11-27), until the Sharing tab: the
    organisation's items (territory_id NULL) for everyone, a territory's for
    its part of the tree.
    """

    def get_queryset(self):
        allowed = allowed_territories.get()
        # FAIL CLOSED like `TerritoryScopedManager` (merge, 2026-11-23): this
        # branch's scope has a third state, NOT_SET, meaning nobody decided --
        # `main`'s manager would have filtered on it as if it were a list.
        if allowed is NOT_SET:
            raise TerritoryScopeMissingError(
                f"{self.model.__name__} was queried with no dealership scope decided."
            )
        qs = super().get_queryset()
        if allowed is None:
            return qs
        return qs.filter(models.Q(territory_id__isnull=True) | models.Q(territory_id__in=allowed))


class ProductCatalog(BaseModel):
    """
    AN ITEM (DMS -> Items, 2026-11-27), in what was the Product Catalog.

    As in Zoho: the item itself (name, optional code, goods or service, unit,
    HSN/SAC, image), then SALES INFORMATION (selling price, tax, sales
    description) and PURCHASE INFORMATION (cost price, purchase description),
    each switched on or off -- at least one, a database check. Only a sellable
    item is offered on quotes. No category and no specs (`0028`).

    Filed at the organisation (territory_id NULL: everyone sees it) or at a
    territory (its part of the tree sees it).
    """

    territory_id = models.UUIDField(null=True, blank=True, db_index=True)

    # ITEMS (the owner, 2026-11-27): this table IS the item list. Its own
    # code (optional; unique when given -- NULL when not, which MySQL lets
    # repeat), Goods or Service, and the unit it is sold in.
    item_code = models.CharField(max_length=40, null=True, blank=True, unique=True)
    item_type = models.CharField(max_length=10, choices=ItemType.choices, default=ItemType.GOODS)
    # Required for GOODS, optional for a SERVICE ("" = none; the owner,
    # 2026-11-27) -- the services' rule.
    unit = models.CharField(max_length=20, blank=True, default="nos")

    name = models.CharField(max_length=255)
    hsn_code = models.CharField(max_length=20, blank=True, default="")
    image = models.FileField(upload_to="products/images/", blank=True, default="")
    is_active = models.BooleanField(default=True)

    # SALES INFORMATION: offered on quotes when switched on.
    is_sellable = models.BooleanField(default=True)
    base_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)  # selling price
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=18)  # the tax
    sales_description = models.TextField(blank=True, default="")

    # PURCHASE INFORMATION: what it costs us, when switched on.
    is_purchasable = models.BooleanField(default=False)
    cost_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    purchase_description = models.TextField(blank=True, default="")

    # INVENTORY (the owner, 2026-11-27, `0029`): "Track inventory for this
    # item", as in Zoho -- GOODS only, and NO accounts (no inventory account,
    # no valuation). Once on it stays on; the opening stock is set when
    # tracking starts and is FIXED after (the owner). One count per item, not
    # per territory. What raises or lowers stock is not decided yet, so stock
    # on hand is the opening stock (`stock_on_hand`).
    track_inventory = models.BooleanField(default=False)
    opening_stock = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    reorder_point = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    # The STORE's shelf name ("Filters"), kept for E-commerce until it is
    # reworked; not on the Items screen.
    category = models.CharField(max_length=100, blank=True, default="")

    objects = ProductCatalogManager()
    all_territories = models.Manager()

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "is_active"]),
        ]
        constraints = [
            # Sales or purchase information, or both: an item with neither is nothing.
            models.CheckConstraint(
                condition=models.Q(is_sellable=True) | models.Q(is_purchasable=True),
                name="item_is_sold_or_bought",
            ),
            # Stock is tracked for goods only, and a tracked item has an
            # opening stock; an untracked one has no stock figures at all.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        track_inventory=True,
                        item_type=ItemType.GOODS,
                        opening_stock__isnull=False,
                        opening_stock__gte=0,
                    )
                    | models.Q(
                        track_inventory=False,
                        opening_stock__isnull=True,
                        reorder_point__isnull=True,
                    )
                ),
                name="item_inventory_is_goods_with_opening_stock",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def is_global(self) -> bool:
        return self.territory_id is None

    @property
    def stock_on_hand(self):
        """The opening stock, until stock movements are decided; None when untracked."""
        return self.opening_stock if self.track_inventory else None


# ============================================================================
# Quotation
# ============================================================================

class QuoteType(models.TextChoices):
    """
    STANDARD or AMC (the owner, 2026-11-27, `0024`). STANDARD was NORMAL; the
    old SPARES quotes became STANDARD (spare PARTS are still a product type).
    """

    STANDARD = "STANDARD", "Standard"
    AMC = "AMC", "AMC"


class AmcType(models.TextChoices):
    COMPREHENSIVE = "COMPREHENSIVE", "Comprehensive"
    NON_COMPREHENSIVE = "NON_COMPREHENSIVE", "Non-Comprehensive"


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


#: India: a quote's send date and its last valid day are India's days (the
#: financial-year numbering uses the same zone).
QUOTE_ZONE = ZoneInfo("Asia/Kolkata")


def quote_today() -> datetime.date:
    """Today, in India. The ONE clock validity is measured by (server side)."""
    return timezone.now().astimezone(QUOTE_ZONE).date()


class QuoteValidity(models.IntegerChoices):
    """
    How long a sent quote holds (the owner, 2026-11-30, like Zoho's payment
    terms): Net 15 / 30 / 45 / 90 days from the day it is SENT.
    """

    NET_15 = 15, "Net 15"
    NET_30 = 30, "Net 30"
    NET_45 = 45, "Net 45"
    NET_90 = 90, "Net 90"


class Quotation(TerritoryScopedModel):
    """
    A price quotation, STANDARD or AMC, for an enquiry -- its only link and
    always its reference (2026-11-28). Converted into a sales order.

    Schema review #08: ``territory_id`` handles scoping. Snapshot fields
    (from_*, to_*) lock the printed address at creation time so the
    quote PDF never silently reprints with new data.

    Frontend ref: Quotation interface — title, quote_no, type, amc_type,
    service_interval, status, from_details, to_details, selected_bank_id,
    items, terms.
    """

    # Lives wherever its enquiry lives.
    home_follows = ("enquiry",)

    # THE QUOTE'S ONLY LINK (2026-11-27). PROTECT, not SET_NULL: a quote is
    # never left pointing at nothing; `delete_enquiry()` deletes quotes first.
    enquiry = models.ForeignKey(
        Enquiry,
        on_delete=models.PROTECT,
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

    # WHAT THE QUOTE IS FOR, AS A NUMBER: ALWAYS ITS ENQUIRY'S (the owner,
    # 2026-11-28), Standard and AMC alike. STORED (the owner's choice,
    # 2026-11-26), set by the service every time the quote is saved. The OC
    # number is its sales order's (`SalesOrder.order_no`), not the quote's.
    reference_no = models.CharField(max_length=50, null=True, blank=True)  # noqa: DJ001 -- NULL = none (the owner)

    quote_type = models.CharField(
        max_length=10,
        choices=QuoteType.choices,
        default=QuoteType.STANDARD,
    )
    amc_type = models.CharField(
        max_length=20,
        choices=AmcType.choices,
        blank=True,
        default="",
    )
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

    # Agent & Deal Commission fields (Internal Only — completely hidden on Company PDF)
    agent_id = models.UUIDField(null=True, blank=True, db_index=True)
    agent_name = models.CharField(max_length=255, blank=True, default="")
    commission_type = models.CharField(max_length=20, default="PERCENTAGE")
    commission_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    commission_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    commission_status = models.CharField(max_length=20, default="NONE")
    commission_payment_ref = models.CharField(max_length=100, blank=True, default="")
    commission_paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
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
    description = models.CharField(max_length=500)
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
        indexes = [
            models.Index(fields=["territory_id", "quotation_id"]),
        ]
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.description} x{self.quantity}"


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

    # Lives wherever the enquiry it confirms lives.
    home_follows = ("enquiry",)

    enquiry = models.OneToOneField(
        Enquiry,
        on_delete=models.PROTECT,
        related_name="confirmed_site",
    )

    @property
    def customer(self) -> Company | None:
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


class SalesOrder(TerritoryScopedModel):
    """
    A SALES ORDER, Zoho's kind: the formal order confirmation (OC) made from a
    sent quote (the owner, 2026-11-28).

    Convert to sales order makes a DRAFT, copying the quote's customer, lines
    and terms; the draft can be edited; Confirm makes it CONFIRMED, confirms its
    quote and closes its enquiry, in one transaction; Void undoes a confirmed
    order while nothing hangs off it. ONE LIVE ORDER PER ENQUIRY AND PER QUOTE --
    the services enforce it under a lock on the enquiry (MySQL has no partial
    unique index, and a voided order stays on record beside its replacement).

    A confirmed order always has its site (a database check): a STANDARD order
    makes its enquiry's; an AMC covers one of the customer's, between
    `amc_start` and `amc_end`, never overlapping another confirmed AMC there.
    """

    # Lives wherever its enquiry lives; reached through a visible enquiry.
    home_follows = ("enquiry",)

    enquiry = models.ForeignKey(Enquiry, on_delete=models.PROTECT, related_name="sales_orders")
    quotation = models.ForeignKey(
        Quotation, on_delete=models.PROTECT, related_name="sales_orders"
    )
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

    # The customer as the order was written (copied from the quote).
    customer_name = models.CharField(max_length=255, blank=True, default="")
    contact_person = models.CharField(max_length=255, blank=True, default="")
    phone = models.CharField(max_length=20, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    gst = models.CharField(max_length=20, blank=True, default="")
    billing_address = models.TextField(blank=True, default="")
    shipping_address = models.TextField(blank=True, default="")
    shipping_pincode = models.CharField(max_length=10, blank=True, default="")

    # AMC orders only.
    amc_type = models.CharField(max_length=20, choices=AmcType.choices, blank=True, default="")
    service_interval = models.CharField(max_length=50, blank=True, default="")
    amc_start = models.DateField(null=True, blank=True)
    amc_end = models.DateField(null=True, blank=True)

    terms = models.TextField(blank=True, default="")
    notes = models.TextField(blank=True, default="")

    confirmed_at = models.DateTimeField(null=True, blank=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.TextField(blank=True, default="")

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["order_no"], name="uq_sales_order_no"),
            # A confirmed order has its site.
            models.CheckConstraint(
                condition=(
                    ~models.Q(status__in=WON_ORDER_STATUSES) | models.Q(site__isnull=False)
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

    @property
    def amount(self) -> float:
        return float(sum((item.total_amount for item in self.items.all()), 0))

    def __str__(self) -> str:
        return f"{self.order_no} ({self.status})"


class SalesOrderItem(TerritoryScopedModel):
    """A line on a sales order, copied from its quote and editable while a draft."""

    home_follows = ("sales_order",)

    sales_order = models.ForeignKey(SalesOrder, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        ProductCatalog,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sales_order_items",
    )
    description = models.CharField(max_length=500)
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


class SalesStatusChange(TerritoryScopedModel):
    """
    THE HISTORY OF EVERY STATUS CHANGE (the owner, 2026-11-28): which document,
    from what to what, who (`created_by_user_id`), when and why. Written only by
    the services' status moves. Every Sales document belongs to an enquiry, so
    the history hangs off it and lives where it does.
    """

    home_follows = ("enquiry",)

    enquiry = models.ForeignKey(Enquiry, on_delete=models.CASCADE, related_name="status_changes")
    document = models.CharField(max_length=20, choices=SalesDocument.choices)
    document_id = models.UUIDField()
    from_status = models.CharField(max_length=20, blank=True, default="")
    to_status = models.CharField(max_length=20)
    reason = models.TextField(blank=True, default="")

    class Meta:
        indexes = [models.Index(fields=["territory_id", "document_id"])]
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.document} {self.from_status} -> {self.to_status}"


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


class TaxMode(models.TextChoices):
    """Same state as the seller: CGST + SGST, half each. Another state: IGST."""

    INTRA = "INTRA", "CGST + SGST"
    INTER = "INTER", "IGST"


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

    # FILED LIKE ANY RECORD A PERSON MAKES: an order's invoice at its
    # enquiry's territory (the service sets it), a standalone one where the
    # person files records (`home_for`). An order's invoice is seen when its
    # enquiry is; a standalone one by its territory (`list_invoices`).
    home_kinds = DEALERSHIP_RECORD

    enquiry = models.ForeignKey(
        Enquiry, on_delete=models.PROTECT, null=True, blank=True, related_name="invoices"
    )
    sales_order = models.ForeignKey(
        "SalesOrder", on_delete=models.PROTECT, null=True, blank=True, related_name="invoices"
    )
    # WHO IT IS FOR: an order's invoice copies its enquiry's; a standalone one
    # names them if picked -- or neither, for a customer typed as new.
    company = models.ForeignKey(
        Company, on_delete=models.PROTECT, null=True, blank=True, related_name="invoices"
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
        indexes = [
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["invoice_no"], name="uq_invoice_no"),
            # An order's invoice belongs to that order's enquiry; a standalone
            # one has neither.
            models.CheckConstraint(
                condition=(
                    models.Q(sales_order__isnull=True, enquiry__isnull=True)
                    | models.Q(sales_order__isnull=False, enquiry__isnull=False)
                ),
                name="invoice_order_and_enquiry_together",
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
        indexes = [models.Index(fields=["territory_id", "invoice_id"])]
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.description} x{self.quantity}"


# ============================================================================
# TechnoCommercialDocument
# ============================================================================

class TechnoCommercialDocument(TerritoryScopedModel):
    """
    Techno-commercial documents uploaded and managed in the DMS Sales module.
    """

    # Filed where its author works: its site and quotation are both optional (merge, 2026-11-23).
    home_kinds = DEALERSHIP_RECORD

    title = models.CharField(max_length=255)
    file = models.FileField(upload_to="sales/techno_commercial/%Y/%m/")
    file_name = models.CharField(max_length=255, blank=True, default="")
    file_size = models.CharField(max_length=50, blank=True, default="")
    mime_type = models.CharField(max_length=100, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    site = models.ForeignKey(
        "ConfirmedSite",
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
    quote_number = models.CharField(max_length=100, blank=True, default="")

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "-created_at"]),
            models.Index(fields=["territory_id", "site"]),
        ]

    def __str__(self) -> str:
        return self.title


# ============================================================================
# AgentPayout & AgentPayoutAttachment (Installment tracking & proof receipts)
# ============================================================================

class AgentPayout(TerritoryScopedModel):
    """
    Individual installment payout towards an agent deal commission or enquiry lead fee.
    """

    # Filed where its author works: its quotation and enquiry are both optional (merge, 2026-11-23).
    home_kinds = DEALERSHIP_RECORD

    quotation = models.ForeignKey(
        Quotation,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="payouts",
    )
    enquiry = models.ForeignKey(
        Enquiry,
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
        indexes = [
            models.Index(fields=["territory_id", "-paid_at"]),
            models.Index(fields=["quotation", "-paid_at"]),
            models.Index(fields=["enquiry", "-paid_at"]),
        ]
        ordering = ["-paid_at"]

    def __str__(self) -> str:
        return f"Payout {self.amount} for {self.agent_name} ({self.payment_ref})"


class AgentPayoutAttachment(TerritoryScopedModel):
    """
    Uploaded proof files (bank transfer counterfoil, screenshot, voucher PDF)
    for an agent installment.
    """

    # Lives wherever its payout lives.
    home_follows = ("payout",)

    payout = models.ForeignKey(
        AgentPayout,
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    file = models.FileField(upload_to="sales/agent_payouts/%Y/%m/")
    file_name = models.CharField(max_length=255, blank=True, default="")
    file_size = models.PositiveIntegerField(default=0)
    mime_type = models.CharField(max_length=100, blank=True, default="")

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "-created_at"]),
        ]

    def __str__(self) -> str:
        return self.file_name or str(self.id)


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

    company = models.ForeignKey(
        Company,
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


class PaymentAttachment(TerritoryScopedModel):
    """Uploaded proof files (UTR receipt, cheque scan) for a PaymentReceived."""

    home_follows = ("payment",)

    payment = models.ForeignKey(
        PaymentReceived, on_delete=models.CASCADE, related_name="attachments"
    )
    file = models.FileField(upload_to="sales/payments_received/%Y/%m/")
    file_name = models.CharField(max_length=255, blank=True, default="")
    file_size = models.PositiveIntegerField(default=0)
    mime_type = models.CharField(max_length=100, blank=True, default="")

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "-created_at"]),
        ]

    def __str__(self) -> str:
        return self.file_name or str(self.id)
