from __future__ import annotations

from rest_framework import serializers

from products.dms.sales.api.serializers import ItemReadSerializer


class StoreCheckoutLineSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1)


class StoreCheckoutSerializer(serializers.Serializer):
    items = StoreCheckoutLineSerializer(many=True, allow_empty=False)
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class StoreItemSerializer(ItemReadSerializer):
    """
    A product in the store, with the stock really left (Inventory's ledger, 2026-12-24).
    The item alone knows only its opening stock.
    """

    stock_on_hand = serializers.SerializerMethodField()

    def get_stock_on_hand(self, obj) -> int | None:
        return self.context["on_hand"].get(obj.id, 0) if obj.track_inventory else None
