"""
Serializers for Sales: shape and field-level validation only.

No business rules here. A serializer validates that a phone number looks like a
phone number; whether this actor may create an enquiry for this dealer is a
service concern, checked where the rule lives.
"""

from __future__ import annotations

from rest_framework import serializers

from core.organizations.identifiers import is_valid_gstin
from products.dms.owners import owner_of

from .. import selectors, services
from ..models import (
    ADDRESS_PARTS,
    LIVE_ORDER_STATUSES,
    QUOTE_ZONE,
    WON_ORDER_STATUSES,
    BankAccount,
    Contact,
    Customer,
    DepositKind,
    Enquiry,
    Followup,
    Invoice,
    InvoiceItem,
    InvoiceStatus,
    Package,
    PackageItem,
    PaymentAllocation,
    PaymentAttachment,
    PaymentMode,
    PaymentReceived,
    PaymentTerms,
    ProductCatalog,
    Quotation,
    QuotationItem,
    QuoteType,
    QuoteValidity,
    SalesOrder,
    SalesOrderItem,
    SalesStatusChange,
    TechnoCommercialDocument,
)


def _order_summary(orders) -> dict | None:
    """The live (draft or confirmed) order among `orders`, as the lists need it."""
    order = next((o for o in orders if o.status in LIVE_ORDER_STATUSES), None)
    if order is None:
        return None
    return {"id": str(order.id), "order_no": order.order_no, "status": order.status}

def validated_gstin(value: str) -> str:
    """A GSTIN in capitals, shape and check digit checked; blank stays blank."""
    if not value or not value.strip():
        return ""
    gstin = value.strip().upper()
    if not is_valid_gstin(gstin):
        raise serializers.ValidationError(
            "That is not a valid GSTIN. Check it against the registration certificate."
        )
    return gstin


# ---- Read Serializers (Outgoing) --------------------------------------------

#: An address block as the API sends it: Zoho's, attention and phone included.
ADDRESS_BLOCK_PARTS = ("attention", *ADDRESS_PARTS, "phone")


def _address(customer: Customer, kind: str) -> dict:
    return {part: getattr(customer, f"{kind}_{part}") for part in ADDRESS_BLOCK_PARTS}


class ContactSerializer(serializers.ModelSerializer):
    """
    A CONTACT PERSON of a customer (2026-12-01, Zoho Inventory's): the name in
    parts and whole, the ways to reach them, and whether they are the primary.
    `phone` is the number to call (mobile, else work phone).
    """

    name = serializers.CharField(read_only=True)
    phone = serializers.CharField(read_only=True)
    is_primary = serializers.SerializerMethodField()

    class Meta:
        model = Contact
        fields = [
            "id",
            "salutation",
            "first_name",
            "last_name",
            "name",
            "email",
            "work_phone",
            "mobile",
            "phone",
            "designation",
            "department",
            "is_primary",
        ]
        read_only_fields = fields

    def get_is_primary(self, obj: Contact) -> bool:
        return bool(obj.is_primary)


class CustomerSerializer(serializers.ModelSerializer):
    """
    A CUSTOMER, ZOHO INVENTORY'S KIND (the owner, 2026-12-01): Business or
    Individual, its display name (`name`), company name, ways to reach it, GST
    and PAN, payment terms, website, the billing and shipping addresses as
    blocks, and its contact persons -- the primary first.
    """

    billing_address = serializers.SerializerMethodField()
    shipping_address = serializers.SerializerMethodField()
    contacts = serializers.SerializerMethodField()

    class Meta:
        model = Customer
        fields = [
            "id",
            "customer_type",
            "name",
            "company_name",
            "email",
            "work_phone",
            "mobile",
            "gst_treatment",
            "gstin",
            "place_of_supply",
            "pan",
            "payment_terms",
            "website",
            "billing_address",
            "shipping_address",
            "contacts",
            "created_at",
            # Where a direct quote or order for them will be filed: the form asks
            # for that territory's bank accounts (R4) and AMC types (Q123).
            "territory_id",
        ]
        read_only_fields = fields

    def get_billing_address(self, obj: Customer) -> dict:
        return _address(obj, "billing")

    def get_shipping_address(self, obj: Customer) -> dict:
        return _address(obj, "shipping")

    def get_contacts(self, obj: Customer) -> list[dict]:
        people = sorted(obj.contacts.all(), key=lambda c: (not c.is_primary, c.created_at))
        return ContactSerializer(people, many=True).data


class CustomerRecordSerializer(CustomerSerializer):
    """A customer on Sales -> Customers: the details, and what points at it."""

    owner = serializers.SerializerMethodField()
    enquiry_count = serializers.IntegerField(read_only=True, default=0)
    # Every sales order of its enquiries, any status (2026-11-30: the panel's
    # Sales Orders tab lists them all, so the count matches it).
    order_count = serializers.IntegerField(read_only=True, default=0)
    # WHERE IT IS FILED (2026-11-30): two customers may share a name in two
    # territories, so the list tells them apart by this. The view passes the
    # names (control plane); the root shows the organisation's name.
    territory_name = serializers.SerializerMethodField()

    class Meta(CustomerSerializer.Meta):
        fields = [
            *CustomerSerializer.Meta.fields,
            "updated_at",
            "enquiry_count",
            "order_count",
            "territory_name",
            "owner",
        ]

    def get_territory_name(self, obj: Customer) -> str:
        names = self.context.get("territory_names", {})
        return names.get(obj.territory_id) or self.context.get("organisation_name", "")

    def get_owner(self, obj) -> dict | None:
        return owner_of(self, obj)


class ContactPickerSerializer(serializers.ModelSerializer):
    """A contact person the enquiry form offers, with the customer it brings."""

    name = serializers.CharField(read_only=True)
    phone = serializers.CharField(read_only=True)
    customer = serializers.SerializerMethodField()

    class Meta:
        model = Contact
        fields = ["id", "name", "email", "phone", "customer"]
        read_only_fields = fields

    def get_customer(self, obj: Contact) -> dict:
        return {"id": str(obj.customer_id), "name": obj.customer.name}


class AddressBlockSerializer(serializers.Serializer):
    attention = serializers.CharField(max_length=255, required=False, allow_blank=True)
    street1 = serializers.CharField(max_length=255, required=False, allow_blank=True)
    street2 = serializers.CharField(max_length=255, required=False, allow_blank=True)
    city = serializers.CharField(max_length=100, required=False, allow_blank=True)
    state = serializers.CharField(max_length=100, required=False, allow_blank=True)
    zip_code = serializers.CharField(max_length=20, required=False, allow_blank=True)
    country = serializers.CharField(max_length=100, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)


class ContactPersonWriteSerializer(serializers.Serializer):
    """One row of the customer form's Contact Persons table; `id` for a person kept."""

    id = serializers.UUIDField(required=False, allow_null=True)
    salutation = serializers.CharField(max_length=10, required=False, allow_blank=True)
    first_name = serializers.CharField(max_length=255, allow_blank=True)
    last_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    work_phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    mobile = serializers.CharField(max_length=20, required=False, allow_blank=True)
    designation = serializers.CharField(max_length=100, required=False, allow_blank=True)
    department = serializers.CharField(max_length=100, required=False, allow_blank=True)
    is_primary = serializers.BooleanField(required=False, default=False)


class CustomerWriteSerializer(serializers.Serializer):
    """
    New Customer / Edit customer. Shape and length only: "a display name is
    required", "one per name per territory", the GSTIN rules and the choices
    are the services'. The address blocks come back FLAT (`billing_city`, ...),
    as the services take them. `contact_persons`, when sent, is the whole list.
    """

    owner_user_id = serializers.UUIDField(required=False, allow_null=True)
    customer_type = serializers.CharField(max_length=10, required=False)
    name = serializers.CharField(max_length=255, allow_blank=True)
    company_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    work_phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    mobile = serializers.CharField(max_length=20, required=False, allow_blank=True)
    gst_treatment = serializers.CharField(max_length=24, required=False, allow_blank=True)
    gstin = serializers.CharField(max_length=15, required=False, allow_blank=True)
    place_of_supply = serializers.CharField(max_length=100, required=False, allow_blank=True)
    pan = serializers.CharField(max_length=10, required=False, allow_blank=True)
    payment_terms = serializers.CharField(max_length=16, required=False, allow_blank=True)
    website = serializers.CharField(max_length=200, required=False, allow_blank=True)
    billing_address = AddressBlockSerializer(required=False)
    shipping_address = AddressBlockSerializer(required=False)
    contact_persons = ContactPersonWriteSerializer(many=True, required=False)

    def validate_gstin(self, value: str) -> str:
        return validated_gstin(value)

    def validate(self, attrs: dict) -> dict:
        for kind in ("billing", "shipping"):
            block = attrs.pop(f"{kind}_address", None)
            if block is not None:
                attrs.update({f"{kind}_{part}": value for part, value in block.items()})
        return attrs


class FollowupReadSerializer(serializers.ModelSerializer):
    entered_date = serializers.DateTimeField(source="created_at", read_only=True)

    class Meta:
        model = Followup
        fields = ["id", "remarks", "next_followup_date", "entered_date"]
        read_only_fields = fields


class QuotationItemReadSerializer(serializers.ModelSerializer):
    base_price = serializers.DecimalField(
        source="locked_base_price",
        max_digits=12,
        decimal_places=2,
    )
    margin = serializers.DecimalField(source="locked_margin", max_digits=5, decimal_places=2)
    gst_rate = serializers.DecimalField(source="locked_gst_rate", max_digits=5, decimal_places=2)
    hsn = serializers.CharField(source="hsn_code")

    class Meta:
        model = QuotationItem
        fields = [
            "id",
            "product_id",
            "item_name",
            "description",
            "hsn",
            "unit",
            "base_price",
            "margin",
            "gst_rate",
            "quantity",
        ]
        read_only_fields = fields


def bank_details(bank: BankAccount | None) -> dict | None:
    """The account as a document prints it, for whoever may see the document."""
    if bank is None:
        return None
    return {
        "bank_name": bank.bank_name,
        "account_no": bank.account_no,
        "ifsc_code": bank.ifsc_code,
        "branch_name": bank.branch_name,
    }


class QuotationReadSerializer(serializers.ModelSerializer):
    owner = serializers.SerializerMethodField()
    items = QuotationItemReadSerializer(many=True)
    from_details = serializers.SerializerMethodField()
    to_details = serializers.SerializerMethodField()
    selected_bank_id = serializers.CharField(source="bank_account_id")
    # R4: the quote carries what it prints -- its reader may work elsewhere and
    # so not see the account itself.
    bank = serializers.SerializerMethodField()
    amount = serializers.SerializerMethodField()
    # THE QUOTE'S DATE IS THE DAY IT WAS SENT (2026-11-30); a draft shows the
    # day it was started.
    date = serializers.SerializerMethodField()
    # VALIDITY: the term, the stored dates, and -- worked out by the server on
    # India's today, every read -- how many days a sent quote has left.
    days_left = serializers.SerializerMethodField()
    is_expired = serializers.SerializerMethodField()
    type = serializers.CharField(source="quote_type")
    paid_amount = serializers.SerializerMethodField()
    balance_amount = serializers.SerializerMethodField()
    payouts = serializers.SerializerMethodField()
    # WHAT THE QUOTE IS FOR: its enquiry, if it was made from one (then
    # `reference_no` is that enquiry's number), and always its CUSTOMER and
    # maybe one of their contact persons (2026-12-02: a quote may have no
    # enquiry). Its live sales order, if any, as a summary.
    enquiry_id = serializers.UUIDField(read_only=True, allow_null=True)
    customer_id = serializers.UUIDField(read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    contact_id = serializers.UUIDField(read_only=True, allow_null=True)
    sales_order = serializers.SerializerMethodField()
    # ITS ENQUIRY, IN SHORT (piece 2-0, 2026-12-09): the Quotations screen reads
    # quotes from their own list now, and a quote's owner may not see the
    # enquiry it came from -- so the few things the screens show of it travel
    # with the quote. Nothing here the quote does not already say elsewhere
    # (its reference is the enquiry's number, its "To" names the contact).
    enquiry = serializers.SerializerMethodField()

    class Meta:
        model = Quotation
        fields = [
            "id",
            "enquiry_id",
            "enquiry",
            "customer_id",
            "customer_name",
            "contact_id",
            "reference_no",
            "sales_order",
            "title",
            "quote_no",
            "type",
            "amc_type",
            "amc_type_id",
            "service_interval",
            "status",
            # REVISIONS (2026-11-30): the version this one replaced, which
            # revision it is (0 = the original) and why it was revised.
            "revised_from_id",
            "revision_no",
            "revision_reason",
            "validity_days",
            "sent_on",
            "valid_until",
            "days_left",
            "is_expired",
            "from_details",
            "to_details",
            "selected_bank_id",
            "bank",
            "items",
            "amount",
            "date",
            "terms",
            "agent_id",
            "agent_name",
            "commission_type",
            "commission_rate",
            "commission_amount",
            "commission_status",
            "commission_payment_ref",
            "commission_paid_at",
            "paid_amount",
            "balance_amount",
            "payouts",
            "created_at",
            "owner",
            "territory_id",
        ]
        read_only_fields = fields

    def get_bank(self, obj: Quotation) -> dict | None:
        return bank_details(obj.bank_account)

    def get_sales_order(self, obj: Quotation) -> dict | None:
        return _order_summary(obj.sales_orders.all())

    def get_enquiry(self, obj: Quotation) -> dict | None:
        enquiry = obj.enquiry
        if enquiry is None:
            return None
        contact = enquiry.the_contact
        return {
            "id": str(enquiry.id),
            "enquiry_no": enquiry.enquiry_no,
            "status": enquiry.status,
            "customer_name": enquiry.party_name,
            "agent_name": enquiry.agent_name,
            "contact": ContactSerializer(contact).data if contact else None,
            "territory_id": str(enquiry.territory_id),
        }

    def get_date(self, obj: Quotation) -> str:
        if obj.sent_on:
            return obj.sent_on.isoformat()
        return obj.created_at.astimezone(QUOTE_ZONE).date().isoformat()

    def get_days_left(self, obj: Quotation) -> int | None:
        return obj.days_left(self.context.get("today"))

    def get_is_expired(self, obj: Quotation) -> bool:
        left = obj.days_left(self.context.get("today"))
        return left is not None and left < 0

    def get_paid_amount(self, obj: Quotation) -> float:
        return float(sum((p.amount for p in obj.payouts.all()), 0))

    def get_balance_amount(self, obj: Quotation) -> float:
        paid = self.get_paid_amount(obj)
        return max(0.0, float(obj.commission_amount) - paid)

    def get_payouts(self, obj: Quotation) -> list[dict]:
        return [
            {
                "id": str(p.id),
                "amount": float(p.amount),
                "payment_ref": p.payment_ref,
                "paid_at": p.paid_at.isoformat() if p.paid_at else None,
                "notes": p.notes,
                "attachments": [
                    {
                        "id": str(att.id),
                        "file_url": att.file.url if att.file else "",
                        "file_name": att.file_name
                        or (att.file.name.split("/")[-1] if att.file else ""),
                        "file_size": att.file_size,
                    }
                    for att in p.attachments.all()
                ],
            }
            for p in obj.payouts.all()
        ]

    def get_from_details(self, obj: Quotation) -> dict:
        return {
            "company_name": obj.from_company_name,
            "contact_person": obj.from_contact_person,
            "phone": obj.from_phone,
            "email": obj.from_email,
            "address": obj.from_address,
            "state": obj.from_state,
            "gst": obj.from_gst,
            "pan": obj.from_pan,
        }

    def get_to_details(self, obj: Quotation) -> dict:
        return {
            "company_name": obj.to_company_name,
            "contact_person": obj.to_contact_person,
            "phone": obj.to_phone,
            "email": obj.to_email,
            "address": obj.to_address,
            "state": obj.to_state,
            "gst": obj.to_gst,
            "pan": obj.to_pan,
        }

    def get_amount(self, obj: Quotation) -> float:
        return float(sum((item.total_amount for item in obj.items.all()), 0))

    def get_owner(self, obj) -> dict | None:
        return owner_of(self, obj)


class EnquiryReadSerializer(serializers.ModelSerializer):
    owner = serializers.SerializerMethodField()
    def get_confirmed_quote_id(self, obj: Enquiry) -> str | None:
        quote = obj.confirmed_quote
        return str(quote.id) if quote else None

    def get_oc_number(self, obj: Enquiry) -> str | None:
        # The confirmed sales order's number (2026-11-28); None until won.
        order = next(
            (o for o in obj.sales_orders.all() if o.status in WON_ORDER_STATUSES), None
        )
        return order.order_no if order else None

    def get_sales_order(self, obj: Enquiry) -> dict | None:
        return _order_summary(obj.sales_orders.all())

    def get_contact(self, obj: Enquiry) -> dict | None:
        contact = obj.the_contact
        return ContactSerializer(contact).data if contact else None

    # Its customer (2026-12-01: every enquiry has one).
    customer = CustomerSerializer(read_only=True)
    # WHO IT IS FOR, by name: the customer's display name (`party_name`).
    customer_name = serializers.CharField(source="party_name", read_only=True)
    # Worked out from the quote it was won on (2026-11-27, `0023`): the enquiry
    # stores neither. None while it is not won.
    confirmed_quote_id = serializers.SerializerMethodField()
    oc_number = serializers.SerializerMethodField()
    sales_order = serializers.SerializerMethodField()
    # Who at the customer: the contact person named, else its primary;
    # `contact_id` is the one actually named (None = not chosen).
    contact = serializers.SerializerMethodField()
    contact_id = serializers.UUIDField(read_only=True, allow_null=True)
    followups = FollowupReadSerializer(many=True, read_only=True)
    quotes = QuotationReadSerializer(many=True, read_only=True, source="quotations")

    class Meta:
        model = Enquiry
        fields = [
            "id",
            "enquiry_no",
            "customer_id",
            "customer_name",
            "customer",
            "contact",
            "contact_id",
            "remarks",
            "status",
            "confirmed_quote_id",
            "oc_number",
            "sales_order",
            "agent_id",
            "agent_name",
            "lead_fee",
            "lead_fee_status",
            "lead_fee_payment_ref",
            "lead_fee_paid_at",
            "followups",
            "quotes",
            "created_at",
            "updated_at",
            "owner",
            "territory_id",
        ]
        read_only_fields = fields

    def get_owner(self, obj) -> dict | None:
        return owner_of(self, obj)


class BankAccountReadSerializer(serializers.ModelSerializer):
    # THE API KEEPS `unit_id` (the browser reads it); the column is
    # `territory_id` on this branch (merge, 2026-11-23).
    unit_id = serializers.UUIDField(source="territory_id", read_only=True, allow_null=True)
    is_org_bank = serializers.BooleanField(read_only=True)
    ownership = serializers.SerializerMethodField()
    territory_name = serializers.SerializerMethodField()

    class Meta:
        model = BankAccount
        fields = [
            "id",
            "unit_id",
            "bank_name",
            "account_no",
            "ifsc_code",
            "branch_name",
            "is_default",
            "is_active",
            "is_org_bank",
            "ownership",
            # R4: whose it is, for the owner's list.
            "territory_name",
        ]
        read_only_fields = fields

    def get_territory_name(self, obj) -> str:
        # The view passes the names (control plane), as for items.
        return self.context.get("territory_names", {}).get(
            obj.territory_id, self.context.get("organisation_name", "")
        )

    def get_ownership(self, obj) -> str:
        return "ORGANIZATION" if obj.territory_id is None else "DEALER"


class ProductPresetReadSerializer(serializers.ModelSerializer):
    hsn = serializers.CharField(source="hsn_code")
    image = serializers.FileField(read_only=True)
    is_global = serializers.BooleanField(read_only=True)
    ownership = serializers.SerializerMethodField()
    # THE API KEEPS `unit_id` (the browser reads it); the column is
    # `territory_id` on this branch (merge, 2026-11-23).
    unit_id = serializers.UUIDField(source="territory_id", read_only=True, allow_null=True)

    class Meta:
        model = ProductCatalog
        fields = [
            "id",
            "unit_id",
            "is_global",
            "ownership",
            "name",
            # Items (2026-11-27): the item, then its sales and purchase information.
            "item_code",
            "item_type",
            "unit",
            "hsn",
            "image",
            "is_active",
            "is_sellable",
            "base_price",
            "gst_rate",
            "sales_description",
            "is_purchasable",
            "cost_price",
            "purchase_description",
            # R3: the organisation shares it with every territory.
            "shared",
        ]
        read_only_fields = fields

    def get_ownership(self, obj) -> str:
        return "OEM" if obj.territory_id is None else "DEALER"


# ---- Write Serializers (Incoming) -------------------------------------------


class BankAccountWriteSerializer(serializers.Serializer):
    bank_name = serializers.CharField(max_length=255)
    account_no = serializers.CharField(max_length=30)
    ifsc_code = serializers.CharField(max_length=15)
    branch_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    # R4: the OWNER's to choose on a new one (the root: the organisation's).
    territory = serializers.UUIDField(required=False, allow_null=True)
    is_default = serializers.BooleanField(required=False, default=False)
    is_active = serializers.BooleanField(required=False, default=True)


class ItemReadSerializer(ProductPresetReadSerializer):
    """DMS -> Items: an item, where it is filed, and how many quotes use it."""

    quote_count = serializers.IntegerField(read_only=True, default=0)
    territory_name = serializers.SerializerMethodField()
    # R3: whether THE VIEWER may change it -- the organisation's items only at
    # the organisation (a shared one is read-only from a territory).
    editable = serializers.SerializerMethodField()
    # Inventory (2026-11-27): the opening stock until movements are decided.
    stock_on_hand = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True, allow_null=True
    )

    class Meta(ProductPresetReadSerializer.Meta):
        fields = [
            *ProductPresetReadSerializer.Meta.fields,
            "track_inventory",
            "opening_stock",
            "reorder_point",
            "stock_on_hand",
            "quote_count",
            "territory_name",
            "editable",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_editable(self, obj) -> bool:
        return obj.territory_id is not None or bool(self.context.get("organisation_level"))

    def get_territory_name(self, obj) -> str:
        # The view passes the names (control plane); the organisation's own
        # items are filed at the top, under the organisation's name.
        names = self.context.get("territory_names", {})
        if obj.territory_id is None:
            return self.context.get("organisation_name", "")
        return names.get(obj.territory_id, "")


class ItemWriteSerializer(serializers.Serializer):
    """
    New Item / Edit Item. Shape only; a name, a unique code, the unit list,
    "sales or purchase information" and a price for each section switched on
    are the services' rules. Multipart (an image) or JSON.
    """

    name = serializers.CharField(max_length=255, allow_blank=True)
    item_code = serializers.CharField(
        max_length=40, required=False, allow_blank=True, allow_null=True
    )
    item_type = serializers.CharField(max_length=10, required=False)
    unit = serializers.CharField(max_length=20, required=False, allow_blank=True)
    hsn = serializers.CharField(max_length=20, source="hsn_code", required=False, allow_blank=True)
    # Sales information
    is_sellable = serializers.BooleanField(required=False)
    base_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False
    )
    gst_rate = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, min_value=0, max_value=100
    )
    sales_description = serializers.CharField(required=False, allow_blank=True)
    # Purchase information
    is_purchasable = serializers.BooleanField(required=False)
    cost_price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    purchase_description = serializers.CharField(required=False, allow_blank=True)
    # R3 (the owner, 2026-12-18): New Item's territory -- the OWNER's to choose
    # (null: the organisation; anybody else's goes where they work) -- and
    # "Shared with territories", on an organisation item only.
    territory = serializers.UUIDField(required=False, allow_null=True)
    shared = serializers.BooleanField(required=False)
    # NO STOCK FIGURES (the owner, 2026-12-18): "Track inventory" left DMS --
    # stock is the Inventory app's (Q149). Sent anyway, they are ignored; an
    # item tracked before keeps its figures (the services still guard them).
    image = serializers.FileField(required=False, allow_null=True)
    remove_image = serializers.BooleanField(required=False, default=False)


class ItemStatusSerializer(serializers.Serializer):
    active = serializers.BooleanField()


class EnquiryCreateSerializer(serializers.Serializer):
    # The customer: picked (customer_id), or named (made if new). One of them is
    # required -- `create_enquiry()` says so. Contact details are the customer's.
    owner_user_id = serializers.UUIDField(required=False, allow_null=True)
    customer_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    # One of the customer's contacts (optional; the service checks it is theirs).
    contact_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    customer_name = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    remarks = serializers.CharField(required=False, allow_blank=True, default="")
    followup_remarks = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        default="",
    )
    followup_next_date = serializers.DateField(required=False, allow_null=True, default=None)
    agent_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    agent_name = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    lead_fee = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, default=0)


class EnquiryUpdateSerializer(serializers.Serializer):
    # Re-point to another customer; its name comes with it.
    owner_user_id = serializers.UUIDField(required=False, allow_null=True)
    customer_id = serializers.UUIDField(required=False, allow_null=True)
    # The enquiry's contact; null clears it.
    contact_id = serializers.UUIDField(required=False, allow_null=True)
    remarks = serializers.CharField(required=False, allow_blank=True)
    agent_id = serializers.UUIDField(required=False, allow_null=True)
    agent_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    lead_fee = serializers.DecimalField(max_digits=10, decimal_places=2, required=False)


class FollowupCreateSerializer(serializers.Serializer):
    remarks = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    next_followup_date = serializers.DateField(required=False, allow_null=True)


class AddressDetailsSerializer(serializers.Serializer):
    company_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    contact_person = serializers.CharField(max_length=255, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    address = serializers.CharField(required=False, allow_blank=True)
    state = serializers.CharField(max_length=100, required=False, allow_blank=True)
    gst = serializers.CharField(max_length=20, required=False, allow_blank=True)
    pan = serializers.CharField(max_length=15, required=False, allow_blank=True)


class QuotationItemCreateSerializer(serializers.Serializer):
    product_id = serializers.UUIDField(required=False, allow_null=True)
    # OPTIONAL (the owner, 2026-12-02): a line names an item, a description, or
    # both -- the services refuse a line with neither. The item's name is the
    # server's, from the item; a client cannot send it.
    description = serializers.CharField(
        max_length=500, required=False, allow_blank=True, default=""
    )
    hsn = serializers.CharField(max_length=20, required=False, allow_blank=True)
    unit = serializers.CharField(max_length=20, required=False, allow_blank=True)
    base_price = serializers.DecimalField(max_digits=12, decimal_places=2)
    margin = serializers.DecimalField(max_digits=5, decimal_places=2)
    gst_rate = serializers.DecimalField(max_digits=5, decimal_places=2)
    quantity = serializers.IntegerField(min_value=1)


class QuotationCreateSerializer(serializers.Serializer):
    owner_user_id = serializers.UUIDField(required=False, allow_null=True)
    title = serializers.CharField(max_length=255)
    # A QUOTE WITH NO ENQUIRY (2026-12-02): who it is for, and the reference
    # typed on it. Ignored on a quote made from an enquiry, which takes the
    # enquiry's customer, contact and number.
    customer_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    contact_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    reference_no = serializers.CharField(
        max_length=50, required=False, allow_blank=True, allow_null=True, default=""
    )
    # Assigned by the server (QT/26-27/0001); whatever a client sends is ignored.
    quote_no = serializers.CharField(max_length=50, required=False, allow_blank=True)
    type = serializers.CharField(max_length=10)
    # Which of the organisation's AMC types (Q123); its name is the server's.
    amc_type_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    service_interval = serializers.CharField(
        max_length=50,
        required=False,
        allow_null=True,
        allow_blank=True,
    )
    # "Save as Draft" (DRAFT) or "Save and Send" (SENT); the server keeps a sent
    # quote sent and refuses anything else (2026-11-28).
    status = serializers.ChoiceField(choices=["DRAFT", "SENT"])
    from_details = AddressDetailsSerializer()
    to_details = AddressDetailsSerializer()
    selected_bank_id = serializers.UUIDField()
    terms = serializers.CharField(required=False, allow_blank=True)
    # Net 15 / 30 / 45 / 90 (2026-11-30); counted from the day it is sent.
    validity_days = serializers.ChoiceField(
        choices=QuoteValidity.values, required=False, default=QuoteValidity.NET_30
    )
    items = QuotationItemCreateSerializer(many=True)
    agent_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    agent_name = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    commission_type = serializers.CharField(max_length=20, required=False, default="PERCENTAGE")
    commission_rate = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, default=0
    )
    commission_amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, default=0
    )


class TechnoCommercialDocumentReadSerializer(serializers.ModelSerializer):
    owner = serializers.SerializerMethodField()
    # Its customer's name; the name typed, on a document from before it had one.
    customer_name = serializers.SerializerMethodField()
    file_url = serializers.SerializerMethodField()

    class Meta:
        model = TechnoCommercialDocument
        fields = [
            "id",
            "title",
            "file_url",
            "file_name",
            "file_size",
            "mime_type",
            "notes",
            "customer",
            "customer_name",
            "site",
            "site_name",
            "quotation",
            "quote_number",
            "created_by_user_id",
            "updated_by_user_id",
            "created_at",
            "updated_at",
            "owner",
            "territory_id",
        ]
        read_only_fields = fields

    def get_customer_name(self, obj: TechnoCommercialDocument) -> str:
        return obj.customer.name if obj.customer_id else obj.site_name

    def get_file_url(self, obj: TechnoCommercialDocument) -> str:
        if obj.file:
            return obj.file.url
        return ""

    def get_owner(self, obj) -> dict | None:
        return owner_of(self, obj)


class TechnoCommercialDocumentWriteSerializer(serializers.Serializer):
    owner_user_id = serializers.UUIDField(required=False, allow_null=True)
    title = serializers.CharField(max_length=255)
    file = serializers.FileField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    # Who it is for (2026-12-24): a customer, or one of its quotations, or (blank) nobody.
    customer = serializers.UUIDField(required=False, allow_null=True)
    quotation = serializers.UUIDField(required=False, allow_null=True)


class TechnoCommercialChoicesSerializer(serializers.Serializer):
    """What the upload form picks from: `{customers, quotations}`."""

    customers = serializers.SerializerMethodField()
    quotations = serializers.SerializerMethodField()

    def get_customers(self, obj) -> list[dict]:
        return [
            {"id": str(c.id), "name": c.name, "detail": c.work_phone or c.mobile or c.email}
            for c in obj["customers"]
        ]

    def get_quotations(self, obj) -> list[dict]:
        return [
            {
                "id": str(q.id),
                "quote_no": q.quote_no,
                "title": q.title,
                "status": q.status,
                "created_at": q.created_at,
                "customer_id": str(q.customer_id),
                "customer_name": q.customer.name,
            }
            for q in obj["quotations"]
        ]


# ---- Status moves and sales orders (2026-11-28) ------------------------------


class ReviseSerializer(serializers.Serializer):
    """Revise a quote: the reason is required (the owner, 2026-11-30)."""

    reason = serializers.CharField(max_length=1000, trim_whitespace=True)


class ReasonSerializer(serializers.Serializer):
    """Reject a quote / void an order: an optional reason, kept in the history."""

    reason = serializers.CharField(required=False, allow_blank=True, default="", max_length=1000)
    # Void only: the caller has seen what it cancels (an AMC's scheduled visits).
    confirm = serializers.BooleanField(required=False, default=False)


class StatusChangeSerializer(serializers.ModelSerializer):
    at = serializers.DateTimeField(source="created_at")
    by_user_id = serializers.UUIDField(source="created_by_user_id")

    class Meta:
        model = SalesStatusChange
        fields = ["id", "document", "from_status", "to_status", "reason", "at", "by_user_id"]
        read_only_fields = fields


class SalesOrderItemReadSerializer(serializers.ModelSerializer):
    base_price = serializers.DecimalField(
        source="locked_base_price", max_digits=12, decimal_places=2
    )
    margin = serializers.DecimalField(source="locked_margin", max_digits=5, decimal_places=2)
    gst_rate = serializers.DecimalField(source="locked_gst_rate", max_digits=5, decimal_places=2)
    hsn = serializers.CharField(source="hsn_code")
    taxable_amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    gst_amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    total_amount = serializers.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        model = SalesOrderItem
        fields = [
            "id",
            "product_id",
            "item_name",
            "description",
            "hsn",
            "unit",
            "base_price",
            "margin",
            "gst_rate",
            "quantity",
            "taxable_amount",
            "gst_amount",
            "total_amount",
        ]
        read_only_fields = fields


class SalesOrderReadSerializer(serializers.ModelSerializer):
    owner = serializers.SerializerMethodField()
    items = SalesOrderItemReadSerializer(many=True)
    amount = serializers.SerializerMethodField()
    type = serializers.CharField(source="order_type")
    # None for an order made from a quote with no enquiry (2026-12-02).
    enquiry_no = serializers.CharField(source="enquiry.enquiry_no", allow_null=True, default=None)
    # None on a DIRECT order (2026-12-02): it has no quote.
    quote_no = serializers.CharField(source="quotation.quote_no", allow_null=True, default=None)
    quote_title = serializers.CharField(source="quotation.title", allow_null=True, default=None)
    site_name = serializers.SerializerMethodField()
    # WHO SELLS: the seller's details as its quote printed them (the quote's
    # "from" snapshot), so the order document matches the quote.
    from_details = serializers.SerializerMethodField()
    # Its draft or issued invoice (one per order, 2026-11-30), for Create Invoice.
    invoice = serializers.SerializerMethodField()
    packing_status = serializers.SerializerMethodField()
    # Whose order it is: New Invoice keeps these companies to their orders (2026-12-01).
    company_id = serializers.UUIDField(source="enquiry.customer_id", read_only=True)

    class Meta:
        model = SalesOrder
        fields = [
            "id",
            "order_no",
            "type",
            "status",
            "enquiry_id",
            "company_id",
            "enquiry_no",
            "customer_id",
            "quotation_id",
            "reference_no",
            "quote_no",
            "quote_title",
            "site_id",
            "site_name",
            "from_details",
            "order_date",
            "expected_date",
            "from_company_name",
            "from_address",
            "from_phone",
            "from_email",
            "from_state",
            "from_gst",
            "from_pan",
            "customer_name",
            "contact_person",
            "phone",
            "email",
            "gst",
            "pan",
            "place_of_supply",
            "billing_address",
            "shipping_address",
            "shipping_pincode",
            "payment_terms",
            "amc_type",
            "amc_type_id",
            "service_interval",
            "amc_start",
            "amc_end",
            "terms",
            "notes",
            "items",
            "amount",
            "confirmed_at",
            "voided_at",
            "void_reason",
            "invoice",
            "packing_status",
            "created_at",
            "updated_at",
            "owner",
            "territory_id",
        ]
        read_only_fields = fields

    def get_amount(self, obj: SalesOrder) -> float:
        return obj.amount

    def get_invoice(self, obj: SalesOrder) -> dict | None:
        invoice = next((i for i in obj.invoices.all() if i.status != InvoiceStatus.VOID), None)
        if invoice is None:
            return None
        return {"id": str(invoice.id), "invoice_no": invoice.invoice_no, "status": invoice.status}

    def get_packing_status(self, obj: SalesOrder) -> str:
        return selectors.packing_status_for_order(obj)

    def get_from_details(self, obj: SalesOrder) -> dict:
        # The order's own "From" (2026-12-02) once it has one.
        if obj.from_company_name:
            return {
                "company_name": obj.from_company_name,
                "address": obj.from_address,
                "state": obj.from_state,
                "phone": obj.from_phone,
                "email": obj.from_email,
                "gst": obj.from_gst,
                "pan": obj.from_pan,
            }
        quote = obj.quotation
        if quote is None:
            # A DIRECT order (2026-12-02): the seller is the territory it lives at.
            return services.seller_details(obj.territory_id)
        return {
            "company_name": quote.from_company_name,
            "address": quote.from_address,
            "state": quote.from_state,
            "phone": quote.from_phone,
            "email": quote.from_email,
            "gst": quote.from_gst,
            "pan": quote.from_pan,
        }

    def get_site_name(self, obj: SalesOrder) -> str | None:
        site = obj.site
        if site is None:
            return None
        return site.site_name or site.address or site.oc_number

    def get_owner(self, obj) -> dict | None:
        return owner_of(self, obj)


class SalesOrderWriteSerializer(serializers.Serializer):
    """Edit a draft order. Every field optional: only what is sent changes."""

    owner_user_id = serializers.UUIDField(required=False, allow_null=True)
    order_date = serializers.DateField(required=False)
    expected_date = serializers.DateField(required=False, allow_null=True)
    customer_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    contact_person = serializers.CharField(max_length=255, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    gst = serializers.CharField(max_length=20, required=False, allow_blank=True)
    billing_address = serializers.CharField(required=False, allow_blank=True)
    shipping_address = serializers.CharField(required=False, allow_blank=True)
    shipping_pincode = serializers.CharField(max_length=10, required=False, allow_blank=True)
    amc_type_id = serializers.UUIDField(required=False, allow_null=True)
    service_interval = serializers.CharField(max_length=50, required=False, allow_blank=True)
    amc_start = serializers.DateField(required=False, allow_null=True)
    amc_end = serializers.DateField(required=False, allow_null=True)
    terms = serializers.CharField(required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)
    # This order's own copy of the customer's payment terms (2026-12-01).
    payment_terms = serializers.ChoiceField(
        choices=["", *PaymentTerms.values], required=False
    )
    # A DIRECT order's own reference (2026-12-02); ignored on an order from a quote.
    reference_no = serializers.CharField(max_length=50, required=False, allow_blank=True)
    # The quote-style From / To blocks (2026-12-02).
    from_company_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    from_address = serializers.CharField(required=False, allow_blank=True)
    from_phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    from_email = serializers.EmailField(required=False, allow_blank=True)
    from_state = serializers.CharField(max_length=100, required=False, allow_blank=True)
    from_gst = serializers.CharField(max_length=20, required=False, allow_blank=True)
    from_pan = serializers.CharField(max_length=15, required=False, allow_blank=True)
    pan = serializers.CharField(max_length=15, required=False, allow_blank=True)
    place_of_supply = serializers.CharField(max_length=100, required=False, allow_blank=True)
    items = QuotationItemCreateSerializer(many=True, required=False)


class SalesOrderCreateSerializer(SalesOrderWriteSerializer):
    """
    New Sales Order: a DIRECT order (2026-12-02), with no quote and no enquiry,
    for the customer named (and maybe one of their contact persons).
    """

    customer_id = serializers.UUIDField()
    contact_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    type = serializers.ChoiceField(choices=QuoteType.values, default=QuoteType.STANDARD)
    items = QuotationItemCreateSerializer(many=True)


class SalesOrderConfirmSerializer(serializers.Serializer):
    # AMC orders: the customer's site it covers; none = make a new site.
    site_id = serializers.UUIDField(required=False, allow_null=True, default=None)


# ---- Invoices (2026-11-30) ---------------------------------------------------


class InvoiceItemReadSerializer(serializers.ModelSerializer):
    hsn = serializers.CharField(source="hsn_code")

    class Meta:
        model = InvoiceItem
        fields = [
            "id",
            "product_id",
            "description",
            "hsn",
            "unit",
            "quantity",
            "base_price",
            "margin",
            "rate",
            "gst_rate",
            "taxable_amount",
            "cgst_amount",
            "sgst_amount",
            "igst_amount",
            "total_amount",
        ]
        read_only_fields = fields


class InvoiceReadSerializer(serializers.ModelSerializer):
    """
    An invoice as Sales -> Invoices, the review page and the printed Tax
    Invoice need it. THE SAME SHAPE FOR THE UNSAVED PREVIEW: pass its lines as
    `context["items"]` (an unsaved invoice has no related rows). Money goes out
    as strings with two decimals (DRF's Decimal), never floats: paise survive.
    """

    items = serializers.SerializerMethodField()
    order_no = serializers.SerializerMethodField()
    order_status = serializers.SerializerMethodField()
    enquiry_no = serializers.SerializerMethodField()
    bank = serializers.SerializerMethodField()

    class Meta:
        model = Invoice
        fields = [
            "id",
            "invoice_no",
            "status",
            "sales_order_id",
            "order_no",
            "order_status",
            "enquiry_id",
            "enquiry_no",
            "company_id",
            "contact_id",
            "invoice_date",
            "tin",
            "po_number",
            "seller_name",
            "seller_gstin",
            "seller_pan",
            "seller_address",
            "seller_state",
            "seller_state_code",
            "seller_phone",
            "seller_email",
            "buyer_name",
            "buyer_gstin",
            "buyer_pan",
            "contact_person",
            "phone",
            "email",
            "billing_address",
            "shipping_address",
            "place_of_supply",
            "place_of_supply_code",
            "tax_mode",
            "subtotal",
            "cgst",
            "sgst",
            "igst",
            "round_off",
            "total",
            "amount_paid",
            "balance_due",
            "credits_applied",
            "return_status",
            # R4: whose bank accounts the invoice and payment forms offer.
            "territory_id",
            "bank_account_id",
            "bank",
            "terms",
            "notes",
            "items",
            "issued_at",
            "voided_at",
            "void_reason",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_items(self, obj: Invoice) -> list:
        items = self.context.get("items")
        if items is None:
            items = obj.items.all()
        return InvoiceItemReadSerializer(items, many=True).data

    def get_order_no(self, obj: Invoice) -> str | None:
        return obj.sales_order.order_no if obj.sales_order_id else None

    def get_order_status(self, obj: Invoice) -> str | None:
        return obj.sales_order.status if obj.sales_order_id else None

    def get_enquiry_no(self, obj: Invoice) -> str | None:
        return obj.enquiry.enquiry_no if obj.enquiry_id else None

    def get_bank(self, obj: Invoice) -> dict | None:
        return bank_details(obj.bank_account)


class InvoiceLineSerializer(serializers.Serializer):
    """A standalone invoice's line, typed or picked from Items."""

    product_id = serializers.UUIDField(required=False, allow_null=True)
    description = serializers.CharField(max_length=500, allow_blank=True)
    hsn = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    unit = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    quantity = serializers.IntegerField(min_value=1)
    base_price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    margin = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=0, required=False, default=0
    )
    gst_rate = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=0, max_value=100, default=18
    )


class InvoiceToDetailsSerializer(serializers.Serializer):
    """The customer as typed on a standalone invoice's form (To: Company / Contact)."""

    buyer_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    contact_person = serializers.CharField(max_length=255, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    billing_address = serializers.CharField(required=False, allow_blank=True)
    shipping_address = serializers.CharField(required=False, allow_blank=True)


class InvoiceChoicesSerializer(serializers.Serializer):
    """
    What the review page sends, to PREVIEW (nothing saved) and to CREATE
    (2026-11-30). Either `order_id` (from a confirmed sales order: its customer
    and lines come with it) or, standalone, `lines` with the customer in
    `to_details` -- a company and/or contact picked to fill it in, or neither
    (the owner, 2026-12-01). The rest are the invoice's own details, plus a
    GSTIN that was missing.
    """

    order_id = serializers.UUIDField(required=False, allow_null=True)
    company_id = serializers.UUIDField(required=False, allow_null=True)
    contact_id = serializers.UUIDField(required=False, allow_null=True)
    lines = InvoiceLineSerializer(many=True, required=False)
    to_details = InvoiceToDetailsSerializer(required=False)
    # Ship To for this invoice only (2026-12-01); left out: the order's / company's.
    shipping_address = serializers.CharField(
        required=False, allow_blank=True, allow_null=True, default=None
    )

    invoice_date = serializers.DateField(required=False, allow_null=True)
    tin = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    po_number = serializers.CharField(max_length=50, required=False, allow_blank=True, default="")
    place_of_supply = serializers.CharField(max_length=100, required=False, allow_blank=True)
    bank_account_id = serializers.UUIDField(required=False, allow_null=True)
    terms = serializers.CharField(required=False, allow_blank=True, allow_null=True, default=None)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    seller_gstin = serializers.CharField(max_length=15, required=False, allow_blank=True)
    buyer_gstin = serializers.CharField(max_length=15, required=False, allow_blank=True)

    def validate_seller_gstin(self, value: str) -> str:
        return validated_gstin(value)

    def validate_buyer_gstin(self, value: str) -> str:
        return validated_gstin(value)

    def validate(self, attrs: dict) -> dict:
        from_order = bool(attrs.get("order_id"))
        if from_order and (attrs.get("company_id") or attrs.get("contact_id")):
            raise serializers.ValidationError(
                "An order's invoice takes the order's customer -- do not pick another."
            )
        if from_order and attrs.get("to_details"):
            raise serializers.ValidationError(
                {"to_details": "An order's invoice takes the order's customer details."}
            )
        if from_order and attrs.get("lines"):
            raise serializers.ValidationError(
                {"lines": "An order's invoice takes the order's lines. Void and redo the order "
                 "to change them."}
            )
        return attrs


class SiteChoiceSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    oc_number = serializers.CharField()
    site_name = serializers.CharField()
    address = serializers.CharField()


class PaymentAllocationReadSerializer(serializers.ModelSerializer):
    invoice_no = serializers.CharField(source="invoice.invoice_no", read_only=True)
    invoice_date = serializers.DateField(source="invoice.invoice_date", read_only=True)
    invoice_total = serializers.DecimalField(
        source="invoice.total", max_digits=14, decimal_places=2, read_only=True
    )
    invoice_status = serializers.CharField(source="invoice.status", read_only=True)

    class Meta:
        model = PaymentAllocation
        fields = [
            "id",
            "invoice_id",
            "invoice_no",
            "invoice_date",
            "invoice_total",
            "invoice_status",
            "amount",
        ]
        read_only_fields = fields


class PaymentAttachmentReadSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = PaymentAttachment
        fields = ["id", "file_name", "file_size", "mime_type", "url", "created_at"]
        read_only_fields = fields

    def get_url(self, obj: PaymentAttachment) -> str:
        return obj.file.url if obj.file else ""


class PaymentReceivedReadSerializer(serializers.ModelSerializer):
    allocations = PaymentAllocationReadSerializer(many=True, read_only=True)
    attachments = PaymentAttachmentReadSerializer(many=True, read_only=True)
    bank = serializers.SerializerMethodField()

    class Meta:
        model = PaymentReceived
        fields = [
            "id",
            "payment_no",
            "status",
            "payment_date",
            "company_id",
            "contact_id",
            "customer_name",
            "amount",
            "bank_charges",
            "mode",
            "reference_no",
            "deposit_kind",
            "bank_account_id",
            "bank",
            "notes",
            "allocations",
            "attachments",
            "recorded_at",
            "voided_at",
            "void_reason",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_bank(self, obj: PaymentReceived) -> dict | None:
        return bank_details(obj.bank_account)


class PaymentAllocationInputSerializer(serializers.Serializer):
    invoice_id = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)


class RecordPaymentSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    payment_date = serializers.DateField(required=False, allow_null=True)
    mode = serializers.ChoiceField(choices=PaymentMode.choices, default=PaymentMode.BANK_TRANSFER)
    reference_no = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
    deposit_kind = serializers.ChoiceField(choices=DepositKind.choices, default=DepositKind.BANK)
    bank_account_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    bank_charges = serializers.DecimalField(
        max_digits=14, decimal_places=2, required=False, default=0
    )
    company_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    contact_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    allocations = PaymentAllocationInputSerializer(many=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class PackableOrderLineSerializer(serializers.Serializer):
    order_item_id = serializers.UUIDField(source="id")
    description = serializers.SerializerMethodField()
    hsn_code = serializers.CharField()
    unit = serializers.CharField()
    ordered_qty = serializers.IntegerField(source="quantity")
    packed_qty = serializers.SerializerMethodField()
    remaining_qty = serializers.SerializerMethodField()

    def get_description(self, obj: SalesOrderItem) -> str:
        return services.order_line_text(obj)

    def _packed(self, obj: SalesOrderItem) -> int:
        packed_map = self.context.get("packed_map", {})
        return packed_map.get(obj.id, 0)

    def get_packed_qty(self, obj: SalesOrderItem) -> int:
        return self._packed(obj)

    def get_remaining_qty(self, obj: SalesOrderItem) -> int:
        return max(0, obj.quantity - self._packed(obj))


class PackableOrderSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    order_no = serializers.CharField()
    order_date = serializers.DateField()
    status = serializers.CharField()
    customer_id = serializers.SerializerMethodField()
    customer_name = serializers.CharField()
    contact_person = serializers.CharField()
    phone = serializers.CharField()
    shipping_address = serializers.CharField()
    billing_address = serializers.CharField()
    lines = serializers.SerializerMethodField()

    def get_customer_id(self, obj: SalesOrder) -> str | None:
        cid = obj.customer_id or (obj.enquiry.customer_id if obj.enquiry_id else None)
        return str(cid) if cid else None

    def get_lines(self, obj: SalesOrder) -> list[dict]:
        packed_map = selectors.packed_quantities_for_order(obj.id)
        return PackableOrderLineSerializer(
            obj.items.all(), many=True, context={"packed_map": packed_map}
        ).data


class PackageItemReadSerializer(serializers.ModelSerializer):
    # Read through the order's line, so packages made before the name was kept
    # (2026-12-23) say what they hold too.
    description = serializers.SerializerMethodField()

    def get_description(self, obj: PackageItem) -> str:
        return services.order_line_text(obj.order_item) or obj.description

    class Meta:
        model = PackageItem
        fields = ["id", "order_item_id", "description", "hsn_code", "unit", "quantity"]
        read_only_fields = fields


class PackageReadSerializer(serializers.ModelSerializer):
    order_no = serializers.CharField(source="sales_order.order_no", read_only=True)
    order_date = serializers.DateField(source="sales_order.order_date", read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    contact_person = serializers.CharField(source="sales_order.contact_person", read_only=True)
    phone = serializers.CharField(source="sales_order.phone", read_only=True)
    from_company_name = serializers.CharField(
        source="sales_order.from_company_name", read_only=True
    )
    from_address = serializers.CharField(source="sales_order.from_address", read_only=True)
    from_phone = serializers.CharField(source="sales_order.from_phone", read_only=True)
    items = PackageItemReadSerializer(many=True, read_only=True)
    total_quantity = serializers.SerializerMethodField()

    class Meta:
        model = Package
        fields = [
            "id",
            "package_no",
            "status",
            "sales_order_id",
            "order_no",
            "order_date",
            "customer_id",
            "customer_name",
            "contact_person",
            "phone",
            "from_company_name",
            "from_address",
            "from_phone",
            "package_date",
            "shipping_address",
            "notes",
            "items",
            "total_quantity",
            "packed_at",
            "voided_at",
            "void_reason",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_total_quantity(self, obj: Package) -> int:
        return sum(item.quantity for item in obj.items.all())


class PackageLineInputSerializer(serializers.Serializer):
    order_item_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1)


class CreatePackageSerializer(serializers.Serializer):
    order_id = serializers.UUIDField()
    package_date = serializers.DateField(required=False, allow_null=True)
    shipping_address = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    lines = PackageLineInputSerializer(many=True)
