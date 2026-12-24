"""Accounts' own serializers for its sales pages (2026-12-17); separate from DMS's on purpose."""

from __future__ import annotations

from rest_framework import serializers

from core.organizations.identifiers import is_valid_gstin
from products.accounts.models import (
    DepositKind,
    Invoice,
    InvoiceItem,
    InvoiceStatus,
    PaymentAllocation,
    PaymentMode,
    PaymentReceived,
)
from products.inventory.packages import selectors as package_selectors
from products.shared.models import (
    BankAccount,
    Contact,
    PaymentTerms,
    QuoteType,
    RecordFile,
    SalesOrder,
    SalesOrderItem,
    SalesStatusChange,
)
from products.shared.owners import owner_of
from products.shared.services import sales_orders as order_services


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
            "source_app",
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


class BankAccountWriteSerializer(serializers.Serializer):
    bank_name = serializers.CharField(max_length=255)
    account_no = serializers.CharField(max_length=30)
    ifsc_code = serializers.CharField(max_length=15)
    branch_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    # R4: the OWNER's to choose on a new one (the root: the organisation's).
    territory = serializers.UUIDField(required=False, allow_null=True)
    is_default = serializers.BooleanField(required=False, default=False)
    is_active = serializers.BooleanField(required=False, default=True)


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
    # Which of the organisation's AMC types (Q123); its name is the server's.
    amc_type_id = serializers.UUIDField(required=False, allow_null=True)
    service_interval = serializers.CharField(max_length=50, required=False, allow_blank=True)
    amc_start = serializers.DateField(required=False, allow_null=True)
    amc_end = serializers.DateField(required=False, allow_null=True)
    terms = serializers.CharField(required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)
    # This order's own copy of the customer's payment terms (2026-12-01).
    payment_terms = serializers.ChoiceField(choices=["", *PaymentTerms.values], required=False)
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
    # The screens' word for the customer.
    company_id = serializers.UUIDField(source="customer_id", read_only=True, allow_null=True)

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
        bank = obj.bank_account
        if bank is None:
            return None
        return {
            "bank_name": bank.bank_name,
            "account_no": bank.account_no,
            "ifsc_code": bank.ifsc_code,
            "branch_name": bank.branch_name,
        }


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
                {
                    "lines": "An order's invoice takes the order's lines. Void and redo the order "
                    "to change them."
                }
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
        model = RecordFile
        fields = ["id", "file_name", "file_size", "mime_type", "url", "created_at"]
        read_only_fields = fields

    def get_url(self, obj: RecordFile) -> str:
        return obj.file.url if obj.file else ""


class PaymentReceivedReadSerializer(serializers.ModelSerializer):
    # The screens' word for the customer.
    company_id = serializers.UUIDField(source="customer_id", read_only=True, allow_null=True)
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
        bank = obj.bank_account
        if bank is None:
            return None
        return {
            "bank_name": bank.bank_name,
            "account_no": bank.account_no,
            "ifsc_code": bank.ifsc_code,
            "branch_name": bank.branch_name,
        }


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


class ContactPickerSerializer(serializers.ModelSerializer):
    """A contact person a form's customer picker offers, with the customer it brings."""

    name = serializers.CharField(read_only=True)
    phone = serializers.CharField(read_only=True)
    customer = serializers.SerializerMethodField()

    class Meta:
        model = Contact
        fields = ["id", "name", "email", "phone", "customer"]
        read_only_fields = fields

    def get_customer(self, obj: Contact) -> dict:
        return {"id": str(obj.customer_id), "name": obj.customer.name}
