"""
CUSTOMERS and their contact persons -- shared: DMS, SMS and Accounts each add them, every app
reads them.
"""

from __future__ import annotations

from django.db import models

from products.shared.homes import DEALERSHIP_RECORD
from products.shared.source import SourceAppRecord
from shared.base_models import OwnedRecord, PeopleScopedManager, TerritoryScopedModel

# ============================================================================
# Customer -- Zoho Inventory's kind -- and its contact persons
# ============================================================================

#: The parts of an address, Zoho's block (the owner, 2026-11-30). A customer has
#: a billing and a shipping one: `billing_<part>` and `shipping_<part>`.
ADDRESS_PARTS = ("street1", "street2", "city", "state", "zip_code", "country")


class CustomerType(models.TextChoices):
    BUSINESS = "BUSINESS", "Business"
    INDIVIDUAL = "INDIVIDUAL", "Individual"


class GstTreatment(models.TextChoices):
    """India's GST treatments, Zoho's list ("" = not set yet)."""

    REGISTERED_REGULAR = "REGISTERED_REGULAR", "Registered Business - Regular"
    REGISTERED_COMPOSITION = "REGISTERED_COMPOSITION", "Registered Business - Composition"
    UNREGISTERED = "UNREGISTERED", "Unregistered Business"
    CONSUMER = "CONSUMER", "Consumer"
    OVERSEAS = "OVERSEAS", "Overseas"
    SEZ = "SEZ", "Special Economic Zone"


#: The treatments that carry a GSTIN (Zoho asks for one with these).
GSTIN_TREATMENTS = (
    GstTreatment.REGISTERED_REGULAR,
    GstTreatment.REGISTERED_COMPOSITION,
    GstTreatment.SEZ,
)


class PaymentTerms(models.TextChoices):
    """
    When an invoice is due ("" = not set). A DEFAULT, COPIED (the owner,
    2026-12-01): sales orders and invoices take it when they are made and keep
    their own copy; changing it here touches only documents made afterwards.
    """

    DUE_ON_RECEIPT = "DUE_ON_RECEIPT", "Due on receipt"
    NET_15 = "NET_15", "Net 15"
    NET_30 = "NET_30", "Net 30"
    NET_45 = "NET_45", "Net 45"
    NET_60 = "NET_60", "Net 60"


class Customer(TerritoryScopedModel, OwnedRecord, SourceAppRecord):
    """
    A CUSTOMER, ZOHO INVENTORY'S KIND (the owner, 2026-12-01): one record, a
    BUSINESS or an INDIVIDUAL, with its contact persons inside it. Replaces
    2026-11-30's separate Companies and Contacts (`dms_sales/0035`-`0037`).

    - `name` is the DISPLAY NAME (required, one per territory, any case): what
      lists, quotes and orders show. `company_name` is the business's legal name.
    - email, work phone, mobile; GST treatment, GSTIN (required for a registered
      or SEZ treatment), place of supply, PAN; payment terms (a default, copied
      into documents); website;
    - a billing and a shipping address, each with attention and phone;
    - its people: `contacts` (`Contact`), one of them the primary.
    """

    home_kinds = DEALERSHIP_RECORD

    customer_type = models.CharField(
        max_length=10, choices=CustomerType.choices, default=CustomerType.BUSINESS
    )
    name = models.CharField(max_length=255)  # the display name
    company_name = models.CharField(max_length=255, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    work_phone = models.CharField(max_length=20, blank=True, default="")
    mobile = models.CharField(max_length=20, blank=True, default="")

    gst_treatment = models.CharField(
        max_length=24, choices=GstTreatment.choices, blank=True, default=""
    )
    gstin = models.CharField(max_length=15, blank=True, default="")
    place_of_supply = models.CharField(max_length=100, blank=True, default="")
    pan = models.CharField(max_length=10, blank=True, default="")
    payment_terms = models.CharField(
        max_length=16, choices=PaymentTerms.choices, blank=True, default=""
    )
    website = models.CharField(max_length=200, blank=True, default="")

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

    # WHOSE IT IS (C72 piece 4, the owner, 2026-11-27): its creator's. Seen by
    # them and everybody above them on DMS's chart, inside the territory wall.
    people_fields = ("created_by_user_id", "owner_user_id")
    objects = PeopleScopedManager()
    # Redeclared AFTER `objects` so `objects` stays the default manager (Django
    # picks the first one declared, and the inherited one would come first).
    all_territories = models.Manager()

    class Meta:
        db_table = "shared_customer"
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
    def primary_contact(self) -> Contact | None:
        """
        The primary contact person: who to reach when no other is named. Reads
        a prefetch of `contacts`; the oldest when (in old data) none is marked.
        """
        people = list(self.contacts.all())
        marked = [person for person in people if person.is_primary]
        if marked:
            return marked[0]
        return min(people, key=lambda c: c.created_at, default=None)

    def __str__(self) -> str:
        return self.name


class Contact(TerritoryScopedModel):
    """
    A CONTACT PERSON of a customer (the owner, 2026-12-01; Zoho Inventory's
    "Contact Persons"): salutation, first and last name, email, work phone,
    mobile, designation, department. Lives INSIDE its customer -- edited on the
    customer's form, filed where the customer is, seen with it. One is the
    PRIMARY (`is_primary` True, or NULL: a unique pair keeps one per customer,
    because MySQL has no partial index -- the trick `Membership.is_owner` uses).
    """

    # Made in whichever app its customer was (`products/shared/source.py`).
    source_follows = "customer"

    home_follows = ("customer",)

    customer = models.ForeignKey(
        Customer,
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
        db_table = "shared_customer_contact"
        indexes = [models.Index(fields=["territory_id", "customer"])]
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "is_primary"], name="uq_contact_one_primary"
            ),
            models.CheckConstraint(
                condition=models.Q(is_primary=True) | models.Q(is_primary__isnull=True),
                name="contact_is_primary_true_or_null",
            ),
        ]

    @property
    def name(self) -> str:
        """The person's name as documents print it: salutation, first, last."""
        return " ".join(p for p in (self.salutation, self.first_name, self.last_name) if p)

    @property
    def phone(self) -> str:
        """The number to call: mobile, else the work phone."""
        return self.mobile or self.work_phone

    def __str__(self) -> str:
        return self.name
