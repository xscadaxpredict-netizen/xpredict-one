"""
Packages and the orders still to pack.
"""

from __future__ import annotations

from rest_framework import serializers

from products.inventory.models import Package, PackageItem
from products.inventory.packages import selectors as package_selectors
from products.shared.models import SalesOrder, SalesOrderItem
from products.shared.services import sales_orders as order_services


class PackableOrderLineSerializer(serializers.Serializer):
    order_item_id = serializers.UUIDField(source="id")
    description = serializers.SerializerMethodField()
    hsn_code = serializers.CharField()
    unit = serializers.CharField()
    ordered_qty = serializers.IntegerField(source="quantity")
    packed_qty = serializers.SerializerMethodField()
    remaining_qty = serializers.SerializerMethodField()

    def get_description(self, obj: SalesOrderItem) -> str:
        return order_services.order_line_text(obj)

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
        packed_map = package_selectors.packed_quantities_for_order(obj.id)
        return PackableOrderLineSerializer(
            obj.items.all(), many=True, context={"packed_map": packed_map}
        ).data


class PackageItemReadSerializer(serializers.ModelSerializer):
    # Read through the order's line, so packages made before the name was kept
    # (2026-12-23) say what they hold too.
    description = serializers.SerializerMethodField()

    def get_description(self, obj: PackageItem) -> str:
        return order_services.order_line_text(obj.order_item) or obj.description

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
