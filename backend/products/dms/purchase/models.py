"""
Purchase models: Vendor, VendorContact, PurchaseOrder, PurchaseOrderItem,
PurchaseOrderHistory.

All inherit ``TerritoryScopedModel``.
"""

from __future__ import annotations

from django.db import models
from django.db.models import F, Value
from django.utils import timezone

from products.dms.homes import DEALERSHIP_RECORD
from products.dms.sales.models import (
    Customer,
    GstTreatment,
    PaymentTerms,
    ProductCatalog,
    SalesOrder,
    TaxMode,
)
from shared.base_models import OwnedRecord, PeopleScopedManager, TerritoryScopedModel


class VendorStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    INACTIVE = "INACTIVE", "Inactive"


class PaymentPriority(models.TextChoices):
    """
    Who to pay first when bills fall due together (the owner, 2026-12-19): a
    supplier to keep happy is HIGH. The Payment Planner sorts by it.
    """

    HIGH = "HIGH", "High"
    NORMAL = "NORMAL", "Normal"
    LOW = "LOW", "Low"


#: The credit days each payment-terms choice means (the owner, 2026-12-19).
TERMS_DAYS = {
    PaymentTerms.DUE_ON_RECEIPT: 0,
    PaymentTerms.NET_15: 15,
    PaymentTerms.NET_30: 30,
    PaymentTerms.NET_45: 45,
    PaymentTerms.NET_60: 60,
}


def terms_for_days(days: int | None) -> str:
    """The payment-terms choice for a number of credit days, or "" when none matches."""
    if days is None:
        return ""
    for terms, n in TERMS_DAYS.items():
        if n == days:
            return terms
    return ""


class Vendor(TerritoryScopedModel):
    """
    A supplier / vendor master, mirroring ``Customer`` for procurement.
    """

    home_kinds = DEALERSHIP_RECORD

    name = models.CharField(max_length=255)  # display name
    company_name = models.CharField(max_length=255, blank=True, default="")
    salutation = models.CharField(max_length=10, blank=True, default="")
    first_name = models.CharField(max_length=255, blank=True, default="")
    last_name = models.CharField(max_length=255, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    work_phone = models.CharField(max_length=20, blank=True, default="")
    mobile = models.CharField(max_length=20, blank=True, default="")
    website = models.CharField(max_length=200, blank=True, default="")

    gst_treatment = models.CharField(
        max_length=24, choices=GstTreatment.choices, blank=True, default=""
    )
    gstin = models.CharField(max_length=15, blank=True, default="")
    pan = models.CharField(max_length=10, blank=True, default="")
    source_of_supply = models.CharField(max_length=100, blank=True, default="")
    payment_terms = models.CharField(
        max_length=16, choices=PaymentTerms.choices, blank=True, default=""
    )
    # THE CREDIT PERIOD, ANY NUMBER OF DAYS (the owner, 2026-12-19): 20, 25...
    # NULL = not set, treated as due on receipt. `payment_terms` follows it when
    # it is one of the presets. Copied onto each purchase order and bill.
    credit_days = models.PositiveSmallIntegerField(null=True, blank=True)
    payment_priority = models.CharField(
        max_length=8, choices=PaymentPriority.choices, default=PaymentPriority.NORMAL
    )

    billing_attention = models.CharField(max_length=255, blank=True, default="")
    billing_street1 = models.CharField(max_length=255, blank=True, default="")
    billing_street2 = models.CharField(max_length=255, blank=True, default="")
    billing_city = models.CharField(max_length=100, blank=True, default="")
    billing_state = models.CharField(max_length=100, blank=True, default="")
    billing_zip_code = models.CharField(max_length=20, blank=True, default="")
    billing_country = models.CharField(max_length=100, blank=True, default="")
    billing_phone = models.CharField(max_length=20, blank=True, default="")

    shipping_attention = models.CharField(max_length=255, blank=True, default="")
    shipping_street1 = models.CharField(max_length=255, blank=True, default="")
    shipping_street2 = models.CharField(max_length=255, blank=True, default="")
    shipping_city = models.CharField(max_length=100, blank=True, default="")
    shipping_state = models.CharField(max_length=100, blank=True, default="")
    shipping_zip_code = models.CharField(max_length=20, blank=True, default="")
    shipping_country = models.CharField(max_length=100, blank=True, default="")
    shipping_phone = models.CharField(max_length=20, blank=True, default="")

    bank_name = models.CharField(max_length=120, blank=True, default="")
    bank_account_name = models.CharField(max_length=255, blank=True, default="")
    bank_account_no = models.CharField(max_length=40, blank=True, default="")
    bank_ifsc = models.CharField(max_length=15, blank=True, default="")

    notes = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=10, choices=VendorStatus.choices, default=VendorStatus.ACTIVE
    )

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "name"]),
            models.Index(fields=["territory_id", "status"]),
            models.Index(fields=["territory_id", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["territory_id", "name"],
                name="uq_vendor_unit_name",
            ),
        ]

    def address(self, kind: str) -> str:
        """The ``billing`` or ``shipping`` address as lines, empty parts left out."""
        prefix = f"{kind}_"
        city_line = ", ".join(
            p
            for p in (
                getattr(self, f"{prefix}city"),
                getattr(self, f"{prefix}state"),
                getattr(self, f"{prefix}zip_code"),
            )
            if p
        )
        parts = [
            getattr(self, f"{prefix}street1"),
            getattr(self, f"{prefix}street2"),
            city_line,
            getattr(self, f"{prefix}country"),
        ]
        return "\n".join(p for p in parts if p)

    @property
    def primary_contact(self) -> VendorContact | None:
        people = list(self.contacts.all())
        marked = [c for c in people if c.is_primary]
        if marked:
            return marked[0]
        return min(people, key=lambda c: c.created_at, default=None)

    def __str__(self) -> str:
        return self.name


class VendorContact(TerritoryScopedModel):
    """A contact person at a vendor."""

    home_follows = ("vendor",)

    vendor = models.ForeignKey(
        Vendor,
        on_delete=models.CASCADE,
        related_name="contacts",
    )
    salutation = models.CharField(max_length=10, blank=True, default="")
    first_name = models.CharField(max_length=255)
    last_name = models.CharField(max_length=255, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    work_phone = models.CharField(max_length=20, blank=True, default="")
    mobile = models.CharField(max_length=20, blank=True, default="")
    designation = models.CharField(max_length=100, blank=True, default="")
    department = models.CharField(max_length=100, blank=True, default="")
    is_primary = models.BooleanField(null=True, blank=True, default=None)

    class Meta:
        indexes = [models.Index(fields=["territory_id", "vendor"])]
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["vendor", "is_primary"], name="uq_vendor_contact_one_primary"
            ),
            models.CheckConstraint(
                condition=models.Q(is_primary=True) | models.Q(is_primary__isnull=True),
                name="vendor_contact_is_primary_true_or_null",
            ),
        ]

    @property
    def name(self) -> str:
        return " ".join(p for p in (self.salutation, self.first_name, self.last_name) if p)

    @property
    def phone(self) -> str:
        return self.mobile or self.work_phone


class PurchaseOrderStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    SENT = "SENT", "Sent"
    CANCELLED = "CANCELLED", "Cancelled"


class DeliveryType(models.TextChoices):
    ORGANIZATION = "ORGANIZATION", "Organization"
    CUSTOMER = "CUSTOMER", "Customer"


class PurchaseOrder(TerritoryScopedModel, OwnedRecord):
    """
    A formal Purchase Order (PO/<CODE>/<FY>/<NNNN>) sent to a vendor.

    Lifecycle: DRAFT -> SENT -> CANCELLED (and DRAFT may be hard-deleted).
    """

    home_kinds = DEALERSHIP_RECORD

    po_no = models.CharField(max_length=50)
    vendor = models.ForeignKey(
        Vendor,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="purchase_orders",
    )
    sales_order = models.ForeignKey(
        SalesOrder,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="purchase_orders",
    )
    delivery_customer = models.ForeignKey(
        Customer,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="drop_ship_purchase_orders",
    )

    status = models.CharField(
        max_length=15,
        choices=PurchaseOrderStatus.choices,
        default=PurchaseOrderStatus.DRAFT,
    )
    po_date = models.DateField(default=timezone.localdate)
    expected_delivery_date = models.DateField(null=True, blank=True)
    reference_no = models.CharField(max_length=50, blank=True, default="")
    payment_terms = models.CharField(
        max_length=16, choices=PaymentTerms.choices, blank=True, default=""
    )
    # The credit agreed on THIS order (2026-12-19): copied from the vendor, editable.
    credit_days = models.PositiveSmallIntegerField(null=True, blank=True)
    shipment_preference = models.CharField(max_length=100, blank=True, default="")
    delivery_type = models.CharField(
        max_length=15,
        choices=DeliveryType.choices,
        default=DeliveryType.ORGANIZATION,
    )

    # Buyer snapshot ("From" — our organization/branch at PO time)
    from_company_name = models.CharField(max_length=255, blank=True, default="")
    from_address = models.TextField(blank=True, default="")
    from_phone = models.CharField(max_length=20, blank=True, default="")
    from_email = models.EmailField(blank=True, default="")
    from_state = models.CharField(max_length=100, blank=True, default="")
    from_gst = models.CharField(max_length=20, blank=True, default="")
    from_pan = models.CharField(max_length=15, blank=True, default="")

    # Vendor snapshot ("Vendor")
    vendor_name = models.CharField(max_length=255, blank=True, default="")
    contact_person = models.CharField(max_length=255, blank=True, default="")
    phone = models.CharField(max_length=20, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    vendor_gst = models.CharField(max_length=20, blank=True, default="")
    vendor_pan = models.CharField(max_length=15, blank=True, default="")
    source_of_supply = models.CharField(max_length=100, blank=True, default="")
    vendor_billing_address = models.TextField(blank=True, default="")

    # Delivery snapshot ("Deliver To")
    delivery_name = models.CharField(max_length=255, blank=True, default="")
    delivery_address = models.TextField(blank=True, default="")
    delivery_phone = models.CharField(max_length=20, blank=True, default="")

    tax_mode = models.CharField(max_length=10, choices=TaxMode.choices, default=TaxMode.INTRA)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    cgst_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    sgst_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    igst_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    round_off = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    terms_and_conditions = models.TextField(blank=True, default="")
    notes = models.TextField(blank=True, default="")
    cancel_reason = models.TextField(blank=True, default="")
    sent_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    # A PURCHASE ORDER IS SOMEBODY'S (the owner, 2026-12-11, who-sees-what 2b-2b):
    # its OWNER and its MAKER, as a quote -- seen by them and those above either
    # on DMS's chart (the people test), inside the territory wall.
    people_fields = ("owner_user_id", "created_by_user_id")
    objects = PeopleScopedManager()
    # After `objects`, so `objects` stays the default manager (see `Customer`).
    all_territories = models.Manager()

    class Meta:
        indexes = [
            models.Index(fields=["territory_id", "status", "-po_date"]),
            models.Index(fields=["territory_id", "vendor", "-po_date"]),
            models.Index(fields=["territory_id", "-created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["territory_id", "po_no"],
                name="uq_purchase_order_unit_po_no",
            ),
        ]

    def __str__(self) -> str:
        return self.po_no


class PurchaseOrderItem(TerritoryScopedModel):
    """A line item on a purchase order."""

    home_follows = ("purchase_order",)

    purchase_order = models.ForeignKey(
        PurchaseOrder,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        ProductCatalog,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="purchase_order_items",
    )
    item_name = models.CharField(max_length=255, blank=True, default="")
    description = models.CharField(max_length=500, blank=True, default="")
    hsn_code = models.CharField(max_length=20, blank=True, default="")
    unit = models.CharField(max_length=20, blank=True, default="")
    quantity = models.PositiveIntegerField(default=1)
    rate = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=18)
    sort_order = models.PositiveIntegerField(default=0)

    taxable_amount = models.GeneratedField(
        expression=F("quantity") * F("rate") * (Value(1) - F("discount_pct") / Value(100)),
        output_field=models.DecimalField(max_digits=14, decimal_places=2),
        db_persist=True,
    )
    gst_amount = models.GeneratedField(
        expression=(
            F("quantity")
            * F("rate")
            * (Value(1) - F("discount_pct") / Value(100))
            * F("gst_rate")
            / Value(100)
        ),
        output_field=models.DecimalField(max_digits=14, decimal_places=2),
        db_persist=True,
    )
    total_amount = models.GeneratedField(
        expression=(
            F("quantity")
            * F("rate")
            * (Value(1) - F("discount_pct") / Value(100))
            * (Value(1) + F("gst_rate") / Value(100))
        ),
        output_field=models.DecimalField(max_digits=14, decimal_places=2),
        db_persist=True,
    )

    class Meta:
        ordering = ["sort_order", "created_at"]
        indexes = [models.Index(fields=["territory_id", "purchase_order_id"])]


class PurchaseOrderHistory(TerritoryScopedModel):
    """Audit trail of every PurchaseOrder lifecycle change."""

    home_follows = ("purchase_order",)

    purchase_order = models.ForeignKey(
        PurchaseOrder,
        on_delete=models.CASCADE,
        related_name="history",
    )
    action = models.CharField(max_length=32)
    from_status = models.CharField(max_length=15, blank=True, default="")
    to_status = models.CharField(max_length=15, blank=True, default="")
    actor_user_id = models.UUIDField(null=True, blank=True)
    actor_name = models.CharField(max_length=255, blank=True, default="")
    reason = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["territory_id", "purchase_order_id"])]


class PurchaseOrderAttachment(TerritoryScopedModel):
    """
    A FILE KEPT ON A PURCHASE ORDER (the owner, 2026-12-18): the PO hard copy,
    a signed scan, the vendor's quotation. PDFs and images, up to 10 MB each.
    Added on the form (and removed there while it is a draft), or later from
    its panel until it is cancelled.
    """

    home_follows = ("purchase_order",)

    purchase_order = models.ForeignKey(
        PurchaseOrder, on_delete=models.CASCADE, related_name="attachments"
    )
    file = models.FileField(upload_to="purchase/orders/%Y/%m/")
    file_name = models.CharField(max_length=255, blank=True, default="")
    file_size = models.PositiveIntegerField(default=0)
    mime_type = models.CharField(max_length=100, blank=True, default="")

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return self.file_name or str(self.id)
