"""
Sales models: Customer, BankAccount, Enquiry, Followup,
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
# Customer
# ============================================================================

class Customer(TerritoryScopedModel):
    """
    A customer managed by a specific dealership: who they are, how to reach
    them and where they are.

    Name, contact person, phone, email, address and pincode. City, state, GST
    and PAN were dropped (`dms_sales/0020`, 2026-11-26). Address and pincode
    came back from the enquiries (`0021`, 2026-11-27): an enquiry no longer
    keeps its own contact details, it reads its customer's.
    """

    # Filed by `confirm_order()` at its enquiry's home.
    home_kinds = DEALERSHIP_RECORD

    name = models.CharField(max_length=255)
    contact_person = models.CharField(max_length=255, blank=True, default="")
    phone = models.CharField(max_length=20, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    address = models.TextField(blank=True, default="")
    pincode = models.CharField(max_length=10, blank=True, default="")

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
    PENDING = "PENDING", "Pending"
    CONFIRMED = "CONFIRMED", "Confirmed"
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
    pincode live on `Customer` only -- and so does the NAME (`0022`): the
    enquiry shows its customer's current name, never a copy that goes stale.
    """

    home_kinds = DEALERSHIP_RECORD

    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name="enquiries",
    )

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
        default=EnquiryStatus.PENDING,
    )
    remarks = models.TextField(blank=True, default="")

    # THE ENQUIRY'S OWN NUMBER, e.g. ENQ/DLM/26-27/0042: its territory's code,
    # the financial year and that territory's count (2026-11-26), assigned by
    # the server at creation and never changed. It tells a customer's several
    # enquiries apart (a name, a date or a remark can repeat). Unique across
    # the organisation, with no condition: MySQL does not enforce those.
    enquiry_no = models.CharField(max_length=30, editable=False)

    # NO confirmed_quote_id AND NO oc_number HERE (the owner, 2026-11-27, `0023`):
    # both were third copies. Which quote won is that quote's own status (and
    # the confirmed site's FK); the OC number is on that quote and its site.
    # `confirmed_quote` below works them out.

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
    # After `objects`, so `objects` stays the default manager (see `Customer`).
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
        The quote this enquiry was won on: while it is CONFIRMED, its machine or
        spares quote whose status is CONFIRMED. An AMC is never the order.

        Reads `quotations` through any prefetch (the enquiry lists prefetch it),
        so a list does not query once per enquiry. Services that have just
        changed a quote's status should read `Quotation.objects` instead.
        """
        if self.status != EnquiryStatus.CONFIRMED:
            return None
        return next(
            (
                quote
                for quote in self.quotations.all()
                if quote.status == QuotationStatus.CONFIRMED and quote.quote_type != QuoteType.AMC
            ),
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


class QuoteReferenceType(models.TextChoices):
    """
    WHAT A QUOTE IS FOR (the owner, 2026-11-27): an enquiry, or a confirmed
    order (its OC). Never nothing -- there is no direct quote. The quote's ONE
    link is its enquiry (`0025`); an order is one-to-one with its enquiry, so
    ORDER_CONFIRMATION means "the enquiry's order" (`Quotation.order`).
    """

    ENQUIRY = "ENQUIRY", "Enquiry"
    ORDER_CONFIRMATION = "ORDER_CONFIRMATION", "Order confirmation"


class AmcType(models.TextChoices):
    COMPREHENSIVE = "COMPREHENSIVE", "Comprehensive"
    NON_COMPREHENSIVE = "NON_COMPREHENSIVE", "Non-Comprehensive"


class QuotationStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    QUOTE_SENT = "QUOTE_SENT", "Quote Sent"
    CONFIRMED = "CONFIRMED", "Confirmed"
    REJECTED = "REJECTED", "Rejected"
    EXPIRED = "EXPIRED", "Expired"


class Quotation(TerritoryScopedModel):
    """
    A price quotation, STANDARD or AMC, for an enquiry or a confirmed order
    (`reference_type`). Its only link is its enquiry; the order of an
    ORDER_CONFIRMATION quote is that enquiry's order (`order`).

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
    # There is no link to the order: an order is one-to-one with its enquiry,
    # so "the order" is this enquiry's (`order` below) -- `0025` dropped the
    # copy that used to sit here (`site`).
    enquiry = models.ForeignKey(
        Enquiry,
        on_delete=models.PROTECT,
        related_name="quotations",
    )
    reference_type = models.CharField(
        max_length=20,
        choices=QuoteReferenceType.choices,
        default=QuoteReferenceType.ENQUIRY,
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

    # WHAT THE QUOTE IS FOR, AS A NUMBER (the owner, 2026-11-26): the enquiry's
    # number, or for an AMC on a confirmed order that order's OC number. STORED
    # (the owner's choice), set by the service every time the quote is saved;
    # NULL where there is none. A copy: renumbering an enquiry does not reach it.
    reference_no = models.CharField(max_length=50, null=True, blank=True)  # noqa: DJ001 -- NULL = none (the owner)

    # THE QUOTE'S OWN ORDER CONFIRMATION NUMBER once it is confirmed:
    # OC/<code>/<FY>/<NNNN>, ONE series for every type (the owner, 2026-11-26)
    # -- a machine order and an AMC contract each get the next. NULL until
    # confirmed. An AMC keeps its number through unconfirm and confirm again;
    # a machine order's number belongs to the order (its site) and moves to
    # whichever of its quotes is the confirmed one.
    oc_number = models.CharField(max_length=50, null=True, blank=True)  # noqa: DJ001 -- NULL = not confirmed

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
    valid_until = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")

    # Agent & Deal Commission fields (Internal Only — completely hidden on Customer PDF)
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
        ]

    @property
    def order(self) -> ConfirmedSite | None:
        """
        The confirmed order this quote is for: its enquiry's order, when the
        quote's reference is ORDER_CONFIRMATION; None for an enquiry quote.
        (An order is one-to-one with its enquiry, so nothing is stored here.)
        """
        if self.reference_type != QuoteReferenceType.ORDER_CONFIRMATION:
            return None
        try:
            return self.enquiry.confirmed_site
        except ConfirmedSite.DoesNotExist:
            return None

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
    THE ORDER: a confirmed installation site, with its OC number -- the pivot
    point of the entire system. Created when a standard quote is confirmed;
    site services, complaints and store orders point to it.

    ITS ONLY LINK IS ITS ENQUIRY, one-to-one (the owner, 2026-11-27, `0026`).
    Its customer is the enquiry's, and the quote that won is the enquiry's
    confirmed quote: `customer` and `confirmed_quote` below read them, and
    nothing is stored twice. The order keeps its own OC number, installation
    address and date -- the plant's, not copies.
    """

    # Lives wherever the enquiry it confirms lives.
    home_follows = ("enquiry",)

    enquiry = models.OneToOneField(
        Enquiry,
        on_delete=models.PROTECT,
        related_name="confirmed_site",
    )

    @property
    def customer(self) -> Customer:
        """The enquiry's customer (a won enquiry's customer cannot change)."""
        return self.enquiry.customer

    @property
    def confirmed_quote(self) -> Quotation | None:
        """The quote that won: the enquiry's confirmed standard quote, if it is won."""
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
        return f"Site: {self.site_name or self.customer.name} ({self.oc_number})"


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
