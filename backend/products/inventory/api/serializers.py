"""Inventory's own shapes (Step 1, 2026-12-22). Shape only -- the rules are in `services`."""

from __future__ import annotations

from decimal import Decimal

from rest_framework import serializers

from products.dms.purchase import receiving
from products.dms.purchase.api.serializers import PurchaseOrderAttachmentSerializer
from products.dms.sales.api.serializers import (
    ItemReadSerializer,
    ItemWriteSerializer,
    PackageReadSerializer,
)

from .. import selectors
from ..challan import EWAY_BILL_ABOVE
from ..models import (
    AdjustmentReason,
    GoodsReceive,
    GoodsReceiveLine,
    ReasonDirection,
    Shipment,
    ShipmentStatus,
    StockAdjustment,
    StockAdjustmentLine,
    StockMovement,
    TransportMode,
    TransportReason,
)

# ---- Items: DMS's item + Track inventory (stock is Inventory's, Q149) ----------------


class InventoryItemWriteSerializer(ItemWriteSerializer):
    """New / Edit Item in Inventory: the item, plus Track inventory and its stock details."""

    track_inventory = serializers.BooleanField(required=False)
    opening_stock = serializers.IntegerField(min_value=0, required=False, allow_null=True)
    reorder_point = serializers.IntegerField(min_value=0, required=False, allow_null=True)


class InventoryItemReadSerializer(ItemReadSerializer):
    """The item with its real stock: on hand from the ledger, value at the cost price."""

    stock_on_hand = serializers.SerializerMethodField()
    stock_value = serializers.SerializerMethodField()
    # Promised on confirmed sales orders not invoiced yet (2026-12-23).
    committed = serializers.SerializerMethodField()

    class Meta(ItemReadSerializer.Meta):
        fields = [*ItemReadSerializer.Meta.fields, "stock_value", "committed"]
        read_only_fields = fields

    def get_stock_on_hand(self, obj):
        if not obj.track_inventory:
            return None
        return self.context.get("on_hand", {}).get(obj.id, 0)

    def get_committed(self, obj) -> int:
        return self.context.get("committed", {}).get(obj.id, 0)

    def get_stock_value(self, obj):
        qty = self.get_stock_on_hand(obj)
        if qty is None:
            return None
        return str((obj.cost_price or 0) * qty)


# ---- Stock on hand / ledger ----------------------------------------------------------


class StockRowSerializer(serializers.Serializer):
    item_id = serializers.UUIDField()
    name = serializers.CharField()
    item_code = serializers.CharField()
    unit = serializers.CharField()
    is_active = serializers.BooleanField()
    on_hand = serializers.IntegerField()
    committed = serializers.IntegerField()
    available = serializers.IntegerField()
    incoming = serializers.IntegerField()
    reorder_point = serializers.IntegerField(allow_null=True)
    cost_price = serializers.DecimalField(max_digits=12, decimal_places=2)
    value = serializers.DecimalField(max_digits=16, decimal_places=2)
    status = serializers.CharField()


class MovementSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display")

    class Meta:
        model = StockMovement
        fields = [
            "id",
            "movement_date",
            "kind",
            "kind_label",
            "quantity",
            "rate",
            "value",
            "balance_after",
            "source_type",
            "source_id",
            "source_number",
            "note",
            "created_at",
        ]
        read_only_fields = fields


class ItemStockSerializer(serializers.Serializer):
    item_id = serializers.UUIDField()
    tracked = serializers.BooleanField()
    on_hand = serializers.IntegerField()
    committed = serializers.IntegerField()
    available = serializers.IntegerField()
    incoming = serializers.IntegerField()
    reorder_point = serializers.IntegerField(allow_null=True)
    cost_price = serializers.DecimalField(max_digits=12, decimal_places=2)
    value = serializers.DecimalField(max_digits=16, decimal_places=2)
    status = serializers.CharField()
    movements = MovementSerializer(many=True)


class LedgerRowSerializer(MovementSerializer):
    """A ledger row: the movement and the running balance over the period shown."""

    balance = serializers.SerializerMethodField()

    class Meta(MovementSerializer.Meta):
        fields = [*MovementSerializer.Meta.fields, "balance"]
        read_only_fields = fields

    def get_balance(self, obj) -> int:
        return self.context["balances"][obj.id]


# ---- Adjustments ---------------------------------------------------------------------


class ReasonSerializer(serializers.ModelSerializer):
    class Meta:
        model = AdjustmentReason
        fields = ["id", "name", "direction", "is_active", "sort_order"]
        read_only_fields = ["id", "sort_order"]


class ReasonWriteSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=80, required=False)
    direction = serializers.ChoiceField(choices=ReasonDirection.values, required=False)
    is_active = serializers.BooleanField(required=False)


class AdjustmentLineReadSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source="item.name")
    item_code = serializers.SerializerMethodField()
    unit = serializers.CharField(source="item.unit")
    rate = serializers.SerializerMethodField()
    value = serializers.SerializerMethodField()

    class Meta:
        model = StockAdjustmentLine
        fields = ["id", "item", "item_name", "item_code", "unit", "quantity", "rate", "value"]
        read_only_fields = fields

    def get_item_code(self, obj) -> str:
        return obj.item.item_code or ""

    def get_rate(self, obj) -> str:
        return str(obj.item.cost_price or 0)

    def get_value(self, obj) -> str:
        return str((obj.item.cost_price or 0) * obj.quantity)


class AdjustmentListSerializer(serializers.ModelSerializer):
    reason_name = serializers.CharField(source="reason.name")
    line_count = serializers.IntegerField(read_only=True)
    quantity_change = serializers.IntegerField(read_only=True)
    value_change = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)

    class Meta:
        model = StockAdjustment
        fields = [
            "id",
            "adjustment_no",
            "adjustment_date",
            "reason",
            "reason_name",
            "reference",
            "status",
            "line_count",
            "quantity_change",
            "value_change",
            "created_at",
        ]
        read_only_fields = fields


class AdjustmentDetailSerializer(serializers.ModelSerializer):
    reason_name = serializers.CharField(source="reason.name")
    lines = AdjustmentLineReadSerializer(many=True)

    class Meta:
        model = StockAdjustment
        fields = [
            "id",
            "adjustment_no",
            "adjustment_date",
            "reason",
            "reason_name",
            "reference",
            "notes",
            "status",
            "posted_at",
            "edited_at",
            "voided_at",
            "void_reason",
            "lines",
            "created_at",
        ]
        read_only_fields = fields


class AdjustmentLineWriteSerializer(serializers.Serializer):
    item_id = serializers.UUIDField()
    quantity = serializers.IntegerField()


class AdjustmentWriteSerializer(serializers.Serializer):
    reason_id = serializers.UUIDField()
    adjustment_date = serializers.DateField(required=False)
    reference = serializers.CharField(max_length=80, required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)
    lines = AdjustmentLineWriteSerializer(many=True)
    post = serializers.BooleanField(required=False, default=False)


class VoidSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=255)


# ---- Goods receives (Step 2, 2026-12-23) ---------------------------------------------


class ReceivableLineSerializer(serializers.Serializer):
    purchase_order_item_id = serializers.UUIDField()
    item_id = serializers.UUIDField()
    item_name = serializers.CharField()
    item_code = serializers.CharField()
    unit = serializers.CharField()
    tracked = serializers.BooleanField()
    ordered = serializers.IntegerField()
    accepted = serializers.IntegerField()
    rejected = serializers.IntegerField()
    pending = serializers.IntegerField()


class ReceivableOrderSerializer(serializers.Serializer):
    """A sent purchase order waiting for its goods, line by line."""

    id = serializers.UUIDField()
    po_no = serializers.CharField()
    po_date = serializers.DateField()
    expected_delivery_date = serializers.DateField(allow_null=True)
    vendor_name = serializers.CharField()
    receive_status = serializers.SerializerMethodField()
    lines = serializers.SerializerMethodField()

    def get_receive_status(self, po) -> str:
        return receiving.receive_status(po)

    def get_lines(self, po) -> list[dict]:
        done = receiving.received_by_line(po)
        rows = []
        for line in receiving.goods_lines(po):
            accepted, rejected = done.get(line.id, (0, 0))
            rows.append(
                {
                    "purchase_order_item_id": line.id,
                    "item_id": line.product_id,
                    "item_name": line.item_name or line.product.name,
                    "item_code": line.product.item_code or "",
                    "unit": line.unit or line.product.unit,
                    "tracked": line.product.track_inventory,
                    "ordered": line.quantity,
                    "accepted": accepted,
                    "rejected": rejected,
                    "pending": max(line.quantity - accepted, 0),
                }
            )
        return ReceivableLineSerializer(rows, many=True).data


class GoodsReceiveLineSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source="item.name")
    unit = serializers.CharField(source="item.unit")
    tracked = serializers.BooleanField(source="item.track_inventory")
    ordered = serializers.IntegerField(
        source="purchase_order_item.quantity", default=None, allow_null=True
    )

    class Meta:
        model = GoodsReceiveLine
        fields = [
            "id",
            "item",
            "item_name",
            "unit",
            "tracked",
            "ordered",
            "accepted",
            "rejected",
            "reject_reason",
            "rate",
        ]
        read_only_fields = fields


class GoodsReceiveSerializer(serializers.ModelSerializer):
    purchase_order_id = serializers.UUIDField(allow_null=True)
    po_no = serializers.CharField(source="purchase_order.po_no", default="")
    lines = GoodsReceiveLineSerializer(many=True)
    attachments = PurchaseOrderAttachmentSerializer(many=True)

    class Meta:
        model = GoodsReceive
        fields = [
            "id",
            "receive_no",
            "status",
            "receive_date",
            "purchase_order_id",
            "po_no",
            "vendor_name",
            "challan_no",
            "notes",
            "bill_id",
            "bill_no",
            "voided_at",
            "void_reason",
            "lines",
            "attachments",
            "created_at",
        ]
        read_only_fields = fields


class ReceiveLineWriteSerializer(serializers.Serializer):
    purchase_order_item_id = serializers.UUIDField()
    accepted = serializers.IntegerField(min_value=0, default=0)
    rejected = serializers.IntegerField(min_value=0, default=0)
    reject_reason = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )


class ReceiveWriteSerializer(serializers.Serializer):
    purchase_order_id = serializers.UUIDField()
    receive_date = serializers.DateField(required=False)
    challan_no = serializers.CharField(max_length=80, required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)
    lines = ReceiveLineWriteSerializer(many=True)


# ---- Shipments (Step 3, 2026-12-23) --------------------------------------------------


class ShipmentSerializer(serializers.ModelSerializer):
    reason_label = serializers.CharField(source="get_reason_display")
    mode_label = serializers.CharField(source="get_mode_display")
    # Over the e-way bill limit with no number yet, and still on the road.
    eway_bill_needed = serializers.SerializerMethodField()

    class Meta:
        model = Shipment
        fields = [
            "id",
            "status",
            "shipped_on",
            "challan_no",
            "challan",
            "reason",
            "reason_label",
            "mode",
            "mode_label",
            "transporter",
            "transporter_id",
            "vehicle_no",
            "lr_no",
            "lr_date",
            "eway_bill_no",
            "eway_bill_needed",
            "boxes",
            "weight",
            "notes",
            "delivered_on",
            "received_by",
        ]
        read_only_fields = fields

    def get_eway_bill_needed(self, obj) -> bool:
        total = Decimal(obj.challan.get("total") or 0)
        return (
            obj.status == ShipmentStatus.SHIPPED
            and not obj.eway_bill_no
            and total > EWAY_BILL_ABOVE
        )


class ShippablePackageSerializer(PackageReadSerializer):
    """A package and how it went out (`shipment` null: still to ship)."""

    shipment = serializers.SerializerMethodField()
    cancelled_challans = serializers.SerializerMethodField()

    class Meta(PackageReadSerializer.Meta):
        fields = [*PackageReadSerializer.Meta.fields, "shipment", "cancelled_challans"]
        read_only_fields = fields

    def get_shipment(self, obj) -> dict | None:
        shipment = selectors.live_shipment(obj)
        return ShipmentSerializer(shipment).data if shipment else None

    def get_cancelled_challans(self, obj) -> list[str]:
        return [
            s.challan_no
            for s in obj.shipments.all()
            if s.status == ShipmentStatus.CANCELLED and s.challan_no
        ]


class TransportWriteSerializer(serializers.Serializer):
    """What may still change while the goods are on the road."""

    mode = serializers.ChoiceField(choices=TransportMode.choices, required=False)
    transporter = serializers.CharField(max_length=120, required=False, allow_blank=True)
    transporter_id = serializers.CharField(max_length=15, required=False, allow_blank=True)
    vehicle_no = serializers.CharField(max_length=20, required=False, allow_blank=True)
    lr_no = serializers.CharField(max_length=60, required=False, allow_blank=True)
    lr_date = serializers.DateField(required=False, allow_null=True)
    eway_bill_no = serializers.CharField(max_length=20, required=False, allow_blank=True)
    boxes = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    weight = serializers.CharField(max_length=40, required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)


class ShipWriteSerializer(TransportWriteSerializer):
    shipped_on = serializers.DateField(required=False)
    reason = serializers.ChoiceField(choices=TransportReason.choices, required=False)
    # Asked only when neither the customer nor their GSTIN says the state.
    place_of_supply = serializers.CharField(max_length=100, required=False, allow_blank=True)


class DeliverWriteSerializer(serializers.Serializer):
    delivered_on = serializers.DateField(required=False)
    received_by = serializers.CharField(max_length=120, required=False, allow_blank=True)


# ---- Home and reports (Step 4, 2026-12-23) -------------------------------------------


class ItemMovementSerializer(MovementSerializer):
    """A movement in a list of many items': whose it is, and that item's balance after it."""

    item_name = serializers.CharField(source="item.name")
    item_code = serializers.SerializerMethodField()
    balance = serializers.IntegerField()

    def get_item_code(self, obj) -> str:
        return obj.item.item_code or ""

    class Meta(MovementSerializer.Meta):
        fields = [*MovementSerializer.Meta.fields, "item", "item_name", "item_code", "balance"]
        read_only_fields = fields


class DashboardSerializer(serializers.Serializer):
    stock_value = serializers.DecimalField(max_digits=16, decimal_places=2)
    items_tracked = serializers.IntegerField()
    low_stock = serializers.IntegerField()
    out_of_stock = serializers.IntegerField()
    to_receive_orders = serializers.IntegerField()
    to_receive_units = serializers.IntegerField()
    to_ship = serializers.IntegerField()
    in_transit = serializers.IntegerField()
    needs_stock = StockRowSerializer(many=True)
    recent = ItemMovementSerializer(many=True)


class StockSummaryRowSerializer(serializers.Serializer):
    item_id = serializers.UUIDField()
    name = serializers.CharField()
    item_code = serializers.CharField()
    unit = serializers.CharField()
    opening = serializers.IntegerField()
    quantity_in = serializers.IntegerField()
    quantity_out = serializers.IntegerField()
    closing = serializers.IntegerField()
    cost_price = serializers.DecimalField(max_digits=12, decimal_places=2)
    value = serializers.DecimalField(max_digits=16, decimal_places=2)


class StockSummarySerializer(serializers.Serializer):
    total_value = serializers.DecimalField(max_digits=16, decimal_places=2)
    rows = StockSummaryRowSerializer(many=True)
