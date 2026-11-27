"""
Serializers for Sales: shape and field-level validation only.

No business rules here. A serializer validates that a phone number looks like a
phone number; whether this actor may create an enquiry for this dealer is a
service concern, checked where the rule lives.
"""

from __future__ import annotations

from rest_framework import serializers

from ..models import (
    BankAccount,
    Customer,
    Enquiry,
    Followup,
    ProductCatalog,
    Quotation,
    QuotationItem,
    TechnoCommercialDocument,
)

# ---- Read Serializers (Outgoing) --------------------------------------------

class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = [
            "id",
            "name",
            "contact_person",
            "phone",
            "email",
            "address",
            "pincode",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class CustomerRecordSerializer(CustomerSerializer):
    """A customer on Sales -> Customers: the details, and what points at it."""

    enquiry_count = serializers.IntegerField(read_only=True, default=0)
    order_count = serializers.IntegerField(read_only=True, default=0)

    class Meta(CustomerSerializer.Meta):
        fields = [*CustomerSerializer.Meta.fields, "updated_at", "enquiry_count", "order_count"]


class CustomerWriteSerializer(serializers.Serializer):
    """
    New Customer / Edit customer. Shape and length only; "a name is required"
    and "one per name per territory" are the services' rules.
    """

    name = serializers.CharField(max_length=255, allow_blank=True)
    contact_person = serializers.CharField(max_length=255, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    address = serializers.CharField(required=False, allow_blank=True)
    pincode = serializers.CharField(max_length=10, required=False, allow_blank=True)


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
    items = QuotationItemReadSerializer(many=True)
    from_details = serializers.SerializerMethodField()
    to_details = serializers.SerializerMethodField()
    selected_bank_id = serializers.CharField(source="bank_account_id")
    amount = serializers.SerializerMethodField()
    date = serializers.DateTimeField(source="created_at")
    type = serializers.CharField(source="quote_type")
    paid_amount = serializers.SerializerMethodField()
    balance_amount = serializers.SerializerMethodField()
    payouts = serializers.SerializerMethodField()
    # WHAT THE QUOTE IS FOR: the enquiry always; for an AMC quote also the
    # confirmed site. `reference_no` says it as a number (the enquiry's, or
    # the order's OC for an AMC on it); `oc_number` is the quote's OWN order
    # confirmation number once confirmed (2026-11-26) -- both model fields.
    enquiry_id = serializers.UUIDField(read_only=True)
    # THE ORDER, worked out (2026-11-27, `0025`): an ORDER_CONFIRMATION quote's
    # order is its enquiry's. Sent as before, so the screens need no change.
    site_id = serializers.SerializerMethodField()
    site_name = serializers.SerializerMethodField()

    class Meta:
        model = Quotation
        fields = [
            "id",
            "enquiry_id",
            "site_id",
            "site_name",
            # ENQUIRY or ORDER_CONFIRMATION (2026-11-27): which of the two it is for.
            "reference_type",
            "reference_no",
            "oc_number",
            "title",
            "quote_no",
            "type",
            "amc_type",
            "service_interval",
            "status",
            "from_details",
            "to_details",
            "selected_bank_id",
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
        ]
        read_only_fields = fields

    def get_site_id(self, obj: Quotation) -> str | None:
        order = obj.order
        return str(order.id) if order else None

    def get_site_name(self, obj: Quotation) -> str | None:
        order = obj.order
        return order.site_name if order else None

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


class EnquiryReadSerializer(serializers.ModelSerializer):
    def get_confirmed_quote_id(self, obj: Enquiry) -> str | None:
        quote = obj.confirmed_quote
        return str(quote.id) if quote else None

    def get_oc_number(self, obj: Enquiry) -> str | None:
        quote = obj.confirmed_quote
        return (quote.oc_number or None) if quote else None

    # The customer's contact details, read where they live (2026-11-27): the
    # enquiry has none of its own.
    customer = CustomerSerializer(read_only=True)
    # The CUSTOMER'S current name (2026-11-27, `0022`): the enquiry keeps no copy.
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    # Worked out from the quote it was won on (2026-11-27, `0023`): the enquiry
    # stores neither. None while it is not won.
    confirmed_quote_id = serializers.SerializerMethodField()
    oc_number = serializers.SerializerMethodField()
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
            "remarks",
            "status",
            "confirmed_quote_id",
            "oc_number",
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
        ]
        read_only_fields = fields


class BankAccountReadSerializer(serializers.ModelSerializer):
    # THE API KEEPS `unit_id` (the browser reads it); the column is
    # `territory_id` on this branch (merge, 2026-11-23).
    unit_id = serializers.UUIDField(source="territory_id", read_only=True, allow_null=True)
    is_org_bank = serializers.BooleanField(read_only=True)
    ownership = serializers.SerializerMethodField()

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
        ]
        read_only_fields = fields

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
    is_default = serializers.BooleanField(required=False, default=False)
    is_active = serializers.BooleanField(required=False, default=True)


class ItemReadSerializer(ProductPresetReadSerializer):
    """DMS -> Items: an item, where it is filed, and how many quotes use it."""

    quote_count = serializers.IntegerField(read_only=True, default=0)
    territory_name = serializers.SerializerMethodField()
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
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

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
    # Inventory (no accounts): goods only, opening stock fixed once saved --
    # the services rules.
    track_inventory = serializers.BooleanField(required=False)
    opening_stock = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    reorder_point = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    image = serializers.FileField(required=False, allow_null=True)
    remove_image = serializers.BooleanField(required=False, default=False)


class ItemStatusSerializer(serializers.Serializer):
    active = serializers.BooleanField()


class EnquiryCreateSerializer(serializers.Serializer):
    # The customer: picked (customer_id), or named (made if new). One of them is
    # required -- `create_enquiry()` says so. Contact details are the customer's.
    customer_id = serializers.UUIDField(required=False, allow_null=True, default=None)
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
    customer_id = serializers.UUIDField(required=False)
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
    description = serializers.CharField(max_length=500)
    hsn = serializers.CharField(max_length=20, required=False, allow_blank=True)
    unit = serializers.CharField(max_length=20, required=False, allow_blank=True)
    base_price = serializers.DecimalField(max_digits=12, decimal_places=2)
    margin = serializers.DecimalField(max_digits=5, decimal_places=2)
    gst_rate = serializers.DecimalField(max_digits=5, decimal_places=2)
    quantity = serializers.IntegerField(min_value=1)


class QuotationCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255)
    # Assigned by the server (QT/26-27/0001); whatever a client sends is ignored.
    quote_no = serializers.CharField(max_length=50, required=False, allow_blank=True)
    type = serializers.CharField(max_length=10)
    amc_type = serializers.CharField(
        max_length=20,
        required=False,
        allow_null=True,
        allow_blank=True,
    )
    service_interval = serializers.CharField(
        max_length=50,
        required=False,
        allow_null=True,
        allow_blank=True,
    )
    status = serializers.CharField(max_length=20)
    # AMC quotes only: the confirmed site the quote is for. The service checks
    # it belongs to the enquiry; a sales or spares quote sent with one is refused.
    site_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    from_details = AddressDetailsSerializer()
    to_details = AddressDetailsSerializer()
    selected_bank_id = serializers.UUIDField()
    terms = serializers.CharField(required=False, allow_blank=True)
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
            "site",
            "site_name",
            "quotation",
            "quote_number",
            "created_by_user_id",
            "updated_by_user_id",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_file_url(self, obj: TechnoCommercialDocument) -> str:
        if obj.file:
            return obj.file.url
        return ""


class TechnoCommercialDocumentWriteSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255)
    file = serializers.FileField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    site = serializers.UUIDField(required=False, allow_null=True)
    site_name = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    quotation = serializers.UUIDField(required=False, allow_null=True)
    quote_number = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
