from rest_framework import serializers

from ..models import (
    CalculatorSettings,
    ECDosingCalculation,
    FeasibilityAttachment,
    FeasibilityLineItem,
    FeasibilityReport,
    MarketingAsset,
)


class CustomerAssetSerializer(serializers.Serializer):
    """
    A customer's machine in EC Dosing's and Feasibility's picker (2026-12-24):
    only what those two pages show or fill in. Its AMC, warranty and notes are
    SMS's, for people who hold SMS.
    """

    id = serializers.UUIDField()
    name = serializers.CharField()
    serial_number = serializers.CharField(allow_null=True)
    item_name = serializers.CharField(source="item.name")
    customer_name = serializers.CharField(source="party_name")
    address = serializers.SerializerMethodField()
    installed_on = serializers.DateField(allow_null=True)

    def get_address(self, obj) -> dict:
        parts = ("street1", "street2", "city", "state", "zip_code", "country")
        return {part: getattr(obj, part) for part in parts}


class MarketingAssetSerializer(serializers.ModelSerializer):
    class Meta:
        model = MarketingAsset
        fields = [
            "id",
            "title",
            "material_type",
            "category",
            "description",
            "file",
            "file_name",
            "file_size",
            "duration",
            "resolution",
            "format",
        ]
        read_only_fields = ["id", "file", "file_name", "file_size"]

class CalculatorSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = CalculatorSettings
        fields = ["constants", "ec_constants"]


class ECDosingCalculationSerializer(serializers.ModelSerializer):
    # THE API KEEPS `unit_id` (the browser reads it); the column is
    # `territory_id` on this branch (merge, 2026-11-23).
    unit_id = serializers.UUIDField(source="territory_id", read_only=True, allow_null=True)
    site_name = serializers.SerializerMethodField()
    asset_name = serializers.SerializerMethodField()

    class Meta:
        model = ECDosingCalculation
        fields = [
            "id",
            "unit_id",
            "site",
            "asset",
            "asset_name",
            "site_name",
            "title",
            "calculation_mode",
            "machine_model",
            "metal_type",
            "water_type",
            "input_params",
            "output_params",
            "notes",
            "created_by_user_id",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "unit_id", "created_at", "updated_at"]

    def get_site_name(self, obj: ECDosingCalculation) -> str:
        if obj.site_name:
            return obj.site_name
        if obj.asset:
            return obj.asset.name
        if obj.site:
            return obj.site.site_name or (obj.site.customer.name if obj.site.customer else "")
        return ""

    def get_asset_name(self, obj: ECDosingCalculation) -> str:
        if obj.asset:
            return obj.asset.name
        return self.get_site_name(obj)


class FeasibilityAttachmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = FeasibilityAttachment
        fields = [
            "id",
            "report",
            "category",
            "title",
            "file",
            "file_name",
            "file_size",
            "caption",
            "created_at",
        ]
        read_only_fields = ["id", "file", "file_name", "file_size", "created_at"]


class FeasibilityLineItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = FeasibilityLineItem
        fields = [
            "id",
            "item_name",
            "specification",
            "quantity",
            "unit",
            "unit_price",
            "total_price",
            "display_order",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "total_price", "created_at", "updated_at"]


class FeasibilityReportSerializer(serializers.ModelSerializer):
    # THE API KEEPS `unit_id` (the browser reads it); the column is
    # `territory_id` on this branch (merge, 2026-11-23).
    unit_id = serializers.UUIDField(source="territory_id", read_only=True, allow_null=True)
    asset_name = serializers.SerializerMethodField()
    attachments = FeasibilityAttachmentSerializer(many=True, read_only=True)
    items = FeasibilityLineItemSerializer(many=True, required=False)

    class Meta:
        model = FeasibilityReport
        fields = [
            "id",
            "proposal_number",
            "site",
            "asset",
            "asset_name",
            "unit_id",
            "site_name",
            "site_location",
            "project_title",
            "proposed_model",
            "model_name",
            "survey_date",
            "capacity_kld",
            "operating_hours",
            "water_type",
            "electrode_metal",
            "target_dose_mg_l",
            "supply_voltage",
            "conductivity_us_cm",
            "abstract",
            "observations",
            "design_parameters",
            "calculated_specs",
            "xpredict_scope",
            "client_scope",
            "terms_conditions",
            "water_specs",
            "status",
            "items",
            "attachments",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "calculated_specs", "created_at", "updated_at"]

    def get_asset_name(self, obj: FeasibilityReport) -> str:
        if obj.asset:
            return obj.asset.name
        return obj.site_name or ""

