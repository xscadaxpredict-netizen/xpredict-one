from rest_framework import serializers

from products.dms.owners import owner_of
from products.dms.sales.models import GstTreatment, PaymentTerms

from .. import receiving
from ..models import (
    DeliveryType,
    PaymentPriority,
    PurchaseOrder,
    PurchaseOrderHistory,
    PurchaseOrderItem,
    Vendor,
    VendorContact,
    VendorStatus,
)


class VendorContactSerializer(serializers.ModelSerializer):
    name = serializers.CharField(read_only=True)
    phone = serializers.CharField(read_only=True)

    class Meta:
        model = VendorContact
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


class VendorContactWriteSerializer(serializers.Serializer):
    salutation = serializers.CharField(max_length=10, required=False, allow_blank=True, default="")
    first_name = serializers.CharField(max_length=255)
    last_name = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    work_phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    mobile = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    designation = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
    department = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    is_primary = serializers.BooleanField(required=False, allow_null=True, default=None)


class VendorReadSerializer(serializers.ModelSerializer):
    contacts = VendorContactSerializer(many=True, read_only=True)
    billing_address = serializers.SerializerMethodField()
    shipping_address = serializers.SerializerMethodField()

    class Meta:
        model = Vendor
        fields = [
            "id",
            "name",
            "company_name",
            "salutation",
            "first_name",
            "last_name",
            "email",
            "work_phone",
            "mobile",
            "website",
            "gst_treatment",
            "gstin",
            "pan",
            "source_of_supply",
            "payment_terms",
            "credit_days",
            "payment_priority",
            "billing_attention",
            "billing_street1",
            "billing_street2",
            "billing_city",
            "billing_state",
            "billing_zip_code",
            "billing_country",
            "billing_phone",
            "billing_address",
            "shipping_attention",
            "shipping_street1",
            "shipping_street2",
            "shipping_city",
            "shipping_state",
            "shipping_zip_code",
            "shipping_country",
            "shipping_phone",
            "shipping_address",
            "bank_name",
            "bank_account_name",
            "bank_account_no",
            "bank_ifsc",
            "notes",
            "status",
            "contacts",
            "created_at",
            "updated_at",
        ]

    def get_billing_address(self, obj: Vendor) -> str:
        return obj.address("billing")

    def get_shipping_address(self, obj: Vendor) -> str:
        return obj.address("shipping")


class VendorWriteSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    company_name = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    salutation = serializers.CharField(max_length=10, required=False, allow_blank=True, default="")
    first_name = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    last_name = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    work_phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    mobile = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    website = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    gst_treatment = serializers.ChoiceField(
        choices=GstTreatment.choices, required=False, allow_blank=True, default=""
    )
    gstin = serializers.CharField(max_length=15, required=False, allow_blank=True, default="")
    pan = serializers.CharField(max_length=10, required=False, allow_blank=True, default="")
    source_of_supply = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
    payment_terms = serializers.ChoiceField(
        choices=PaymentTerms.choices, required=False, allow_blank=True, default=""
    )
    credit_days = serializers.IntegerField(
        min_value=0, max_value=365, required=False, allow_null=True
    )
    payment_priority = serializers.ChoiceField(
        choices=PaymentPriority.choices, required=False, default=PaymentPriority.NORMAL
    )
    billing_attention = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    billing_street1 = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    billing_street2 = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    billing_city = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
    billing_state = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
    billing_zip_code = serializers.CharField(
        max_length=20, required=False, allow_blank=True, default=""
    )
    billing_country = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
    billing_phone = serializers.CharField(
        max_length=20, required=False, allow_blank=True, default=""
    )
    shipping_attention = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    shipping_street1 = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    shipping_street2 = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    shipping_city = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
    shipping_state = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
    shipping_zip_code = serializers.CharField(
        max_length=20, required=False, allow_blank=True, default=""
    )
    shipping_country = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
    shipping_phone = serializers.CharField(
        max_length=20, required=False, allow_blank=True, default=""
    )
    bank_name = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    bank_account_name = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    bank_account_no = serializers.CharField(
        max_length=40, required=False, allow_blank=True, default=""
    )
    bank_ifsc = serializers.CharField(max_length=15, required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    status = serializers.ChoiceField(
        choices=VendorStatus.choices, required=False, default=VendorStatus.ACTIVE
    )
    contacts = VendorContactWriteSerializer(many=True, required=False)


class VendorStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=VendorStatus.choices)


class PurchaseOrderItemReadSerializer(serializers.ModelSerializer):
    product_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = PurchaseOrderItem
        fields = [
            "id",
            "product_id",
            "item_name",
            "description",
            "hsn_code",
            "unit",
            "quantity",
            "rate",
            "discount_pct",
            "gst_rate",
            "taxable_amount",
            "gst_amount",
            "total_amount",
            "sort_order",
        ]


class PurchaseOrderReceiveLineSerializer(serializers.Serializer):
    """How much of one goods line has arrived (Inventory, 2026-12-23)."""

    item_id = serializers.UUIDField()
    accepted = serializers.IntegerField()
    rejected = serializers.IntegerField()


class PurchaseOrderHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = PurchaseOrderHistory
        fields = [
            "id",
            "action",
            "from_status",
            "to_status",
            "actor_user_id",
            "actor_name",
            "reason",
            "created_at",
        ]


class PurchaseOrderAttachmentSerializer(serializers.Serializer):
    """A file kept on a purchase order (the owner, 2026-12-18)."""

    id = serializers.UUIDField(read_only=True)
    file_name = serializers.CharField(read_only=True)
    file_size = serializers.IntegerField(read_only=True)
    mime_type = serializers.CharField(read_only=True)
    url = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField(read_only=True)

    def get_url(self, obj) -> str:
        return obj.file.url if obj.file else ""


class PurchaseOrderReadSerializer(serializers.ModelSerializer):
    vendor_id = serializers.UUIDField(read_only=True)
    sales_order_id = serializers.UUIDField(read_only=True, allow_null=True)
    sales_order_no = serializers.CharField(
        source="sales_order.order_no", read_only=True, default=""
    )
    delivery_customer_id = serializers.UUIDField(read_only=True, allow_null=True)
    items = PurchaseOrderItemReadSerializer(many=True, read_only=True)
    history = PurchaseOrderHistorySerializer(many=True, read_only=True)
    attachments = PurchaseOrderAttachmentSerializer(many=True, read_only=True)
    # Its owner (2b-2b): `{id, name}`; and where it is filed, for the Owner picker.
    owner = serializers.SerializerMethodField()
    territory_id = serializers.UUIDField(read_only=True)
    # What has arrived (Inventory's goods receives, 2026-12-23): "" when nothing
    # on it can be received; `received` has a row per goods line.
    receive_status = serializers.SerializerMethodField()
    received = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseOrder
        fields = [
            "receive_status",
            "received",
            "id",
            "po_no",
            "vendor_id",
            "sales_order_id",
            "sales_order_no",
            "delivery_customer_id",
            "status",
            "po_date",
            "expected_delivery_date",
            "reference_no",
            "payment_terms",
            "credit_days",
            "shipment_preference",
            "delivery_type",
            "from_company_name",
            "from_address",
            "from_phone",
            "from_email",
            "from_state",
            "from_gst",
            "from_pan",
            "vendor_name",
            "contact_person",
            "phone",
            "email",
            "vendor_gst",
            "vendor_pan",
            "source_of_supply",
            "vendor_billing_address",
            "delivery_name",
            "delivery_address",
            "delivery_phone",
            "tax_mode",
            "subtotal",
            "cgst_total",
            "sgst_total",
            "igst_total",
            "round_off",
            "total_amount",
            "terms_and_conditions",
            "notes",
            "cancel_reason",
            "sent_at",
            "cancelled_at",
            "items",
            "history",
            "attachments",
            "owner",
            "territory_id",
            "created_at",
            "updated_at",
        ]

    def get_owner(self, obj: PurchaseOrder) -> dict | None:
        return owner_of(self, obj)

    def get_receive_status(self, obj: PurchaseOrder) -> str:
        return receiving.receive_status(obj)

    def get_received(self, obj: PurchaseOrder) -> list[dict]:
        totals = receiving.received_by_line(obj)
        rows = [
            {
                "item_id": line.id,
                "accepted": totals.get(line.id, (0, 0))[0],
                "rejected": totals.get(line.id, (0, 0))[1],
            }
            for line in receiving.goods_lines(obj)
        ]
        return PurchaseOrderReceiveLineSerializer(rows, many=True).data


class PurchaseOrderItemWriteSerializer(serializers.Serializer):
    product_id = serializers.UUIDField(required=False, allow_null=True)
    item_name = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    description = serializers.CharField(
        max_length=500, required=False, allow_blank=True, default=""
    )
    hsn_code = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    unit = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    quantity = serializers.IntegerField(min_value=1)
    rate = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    discount_pct = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=0, max_value=100, required=False, default=0
    )
    gst_rate = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=0, max_value=100, required=False, default=18
    )


class PurchaseOrderWriteSerializer(serializers.Serializer):
    # Its owner (2b-2b): somebody who can see its territory; empty = the maker.
    owner_user_id = serializers.UUIDField(required=False, allow_null=True)
    vendor_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    vendor_name = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    contact_person = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    vendor_gst = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    vendor_pan = serializers.CharField(max_length=15, required=False, allow_blank=True, default="")
    vendor_billing_address = serializers.CharField(required=False, allow_blank=True, default="")
    sales_order_id = serializers.UUIDField(required=False, allow_null=True)
    delivery_customer_id = serializers.UUIDField(required=False, allow_null=True)
    po_date = serializers.DateField(required=False, allow_null=True)
    expected_delivery_date = serializers.DateField(required=False, allow_null=True)
    reference_no = serializers.CharField(
        max_length=50, required=False, allow_blank=True, default=""
    )
    payment_terms = serializers.ChoiceField(
        choices=PaymentTerms.choices, required=False, allow_blank=True, default=""
    )
    credit_days = serializers.IntegerField(
        min_value=0, max_value=365, required=False, allow_null=True
    )
    shipment_preference = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
    delivery_type = serializers.ChoiceField(
        choices=DeliveryType.choices, required=False, default=DeliveryType.ORGANIZATION
    )
    from_company_name = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    from_address = serializers.CharField(required=False, allow_blank=True, default="")
    from_phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    from_email = serializers.EmailField(required=False, allow_blank=True, default="")
    from_state = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    from_gst = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    from_pan = serializers.CharField(max_length=15, required=False, allow_blank=True, default="")
    source_of_supply = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
    delivery_name = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    delivery_address = serializers.CharField(required=False, allow_blank=True, default="")
    delivery_phone = serializers.CharField(
        max_length=20, required=False, allow_blank=True, default=""
    )
    terms_and_conditions = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    send_now = serializers.BooleanField(required=False, default=False)
    items = PurchaseOrderItemWriteSerializer(many=True)


class CancelPurchaseOrderSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")
