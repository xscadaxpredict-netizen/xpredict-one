"""
Purchase orders, as every app's endpoints send and take them.
"""

from __future__ import annotations

from rest_framework import serializers

from products.shared import receiving
from products.shared.models import (
    DeliveryType,
    PaymentTerms,
    PurchaseOrder,
    PurchaseOrderHistory,
    PurchaseOrderItem,
)
from products.shared.owners import owner_of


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
            "source_app",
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
            "source_app",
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
