"""
VENDORS and their contact persons -- shared: DMS, Accounts and Procurement each add them.
"""

from __future__ import annotations

from django.db import models

from products.shared.homes import DEALERSHIP_RECORD
from products.shared.models.customers import GstTreatment, PaymentTerms
from products.shared.source import SourceAppRecord
from shared.base_models import TerritoryScopedModel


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


class Vendor(TerritoryScopedModel, SourceAppRecord):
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
        db_table = "shared_vendor"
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

    # Made in whichever app its vendor was (`products/shared/source.py`).
    source_follows = "vendor"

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
        db_table = "shared_vendor_contact"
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
