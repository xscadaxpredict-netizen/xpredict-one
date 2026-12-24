"""
Items, as every app's endpoints send and take them.
"""

from __future__ import annotations

from rest_framework import serializers

from products.shared.models import ProductCatalog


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


class ItemReadSerializer(ProductPresetReadSerializer):
    """DMS -> Items: an item, where it is filed, and how many quotes use it."""

    quote_count = serializers.IntegerField(read_only=True, default=0)
    territory_name = serializers.SerializerMethodField()
    # R3: whether THE VIEWER may change it -- the organisation's items only at
    # the organisation (a shared one is read-only from a territory).
    editable = serializers.SerializerMethodField()
    # Inventory (2026-11-27): the opening stock until movements are decided.
    stock_on_hand = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True, allow_null=True
    )

    class Meta(ProductPresetReadSerializer.Meta):
        fields = [
            "source_app",
            *ProductPresetReadSerializer.Meta.fields,
            "track_inventory",
            "opening_stock",
            "reorder_point",
            "stock_on_hand",
            "quote_count",
            "territory_name",
            "editable",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_editable(self, obj) -> bool:
        return obj.territory_id is not None or bool(self.context.get("organisation_level"))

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
    # R3 (the owner, 2026-12-18): New Item's territory -- the OWNER's to choose
    # (null: the organisation; anybody else's goes where they work) -- and
    # "Shared with territories", on an organisation item only.
    territory = serializers.UUIDField(required=False, allow_null=True)
    shared = serializers.BooleanField(required=False)
    # NO STOCK FIGURES (the owner, 2026-12-18): "Track inventory" left DMS --
    # stock is the Inventory app's (Q149). Sent anyway, they are ignored; an
    # item tracked before keeps its figures (the services still guard them).
    image = serializers.FileField(required=False, allow_null=True)
    remove_image = serializers.BooleanField(required=False, default=False)


class ItemStatusSerializer(serializers.Serializer):
    active = serializers.BooleanField()
