"""Accounts' own serializers for its form helpers (2026-12-17)."""

from __future__ import annotations

from rest_framework import serializers

from products.dms.sales.models import (
    ProductCatalog,
)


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
