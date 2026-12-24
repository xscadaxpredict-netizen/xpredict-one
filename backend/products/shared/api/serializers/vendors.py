"""
Vendors, as every app's endpoints send and take them.
"""

from __future__ import annotations

from rest_framework import serializers

from products.shared.models import (
    GstTreatment,
    PaymentPriority,
    PaymentTerms,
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
            "source_app",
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
