"""
Serializers for Sales: shape and field-level validation only.

No business rules here. A serializer validates that a phone number looks like a
phone number; whether this actor may create an enquiry for this dealer is a
service concern, checked where the rule lives.
"""

from __future__ import annotations

from rest_framework import serializers

from products.accounts.models import InvoiceStatus
from products.dms.sales.models import (
    Enquiry,
    Followup,
    Quotation,
    QuotationItem,
    QuoteValidity,
    TechnoCommercialDocument,
)
from products.inventory.packages import selectors as package_selectors
from products.shared.api.serializers import ContactSerializer, CustomerSerializer, bank_details
from products.shared.dates import QUOTE_ZONE
from products.shared.models import (
    LIVE_ORDER_STATUSES,
    WON_ORDER_STATUSES,
    Contact,
    PaymentTerms,
    QuoteType,
    SalesOrder,
    SalesOrderItem,
    SalesStatusChange,
)
from products.shared.owners import owner_of
from products.shared.services import sales_orders as order_services


def _order_summary(orders) -> dict | None:
    """The live (draft or confirmed) order among `orders`, as the lists need it."""
    order = next((o for o in orders if o.status in LIVE_ORDER_STATUSES), None)
    if order is None:
        return None
    return {"id": str(order.id), "order_no": order.order_no, "status": order.status}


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


class StatusChangeSerializer(serializers.ModelSerializer):
    at = serializers.DateTimeField(source="created_at")
    by_user_id = serializers.UUIDField(source="created_by_user_id")

    class Meta:
        model = SalesStatusChange
        fields = [
            "id",
            "source_app",
            "document",
            "from_status",
            "to_status",
            "reason",
            "at",
            "by_user_id",
        ]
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
            "source_app",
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
        return package_selectors.packing_status_for_order(obj)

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
            return order_services.seller_details(obj.territory_id)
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


class SiteChoiceSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    oc_number = serializers.CharField()
    site_name = serializers.CharField()
    address = serializers.CharField()
