from __future__ import annotations

from rest_framework import serializers


class StoreCheckoutLineSerializer(serializers.Serializer):
    product_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1)


class StoreCheckoutSerializer(serializers.Serializer):
    items = StoreCheckoutLineSerializer(many=True, allow_empty=False)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
