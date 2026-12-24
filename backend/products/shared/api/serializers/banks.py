"""
Bank accounts, as every app's endpoints send and take them.
"""

from __future__ import annotations

from rest_framework import serializers

from products.shared.models import BankAccount


def bank_details(bank: BankAccount | None) -> dict | None:
    """The account as a document prints it, for whoever may see the document."""
    if bank is None:
        return None
    return {
        "bank_name": bank.bank_name,
        "account_no": bank.account_no,
        "ifsc_code": bank.ifsc_code,
        "branch_name": bank.branch_name,
    }


class BankAccountReadSerializer(serializers.ModelSerializer):
    # THE API KEEPS `unit_id` (the browser reads it); the column is
    # `territory_id` on this branch (merge, 2026-11-23).
    unit_id = serializers.UUIDField(source="territory_id", read_only=True, allow_null=True)
    is_org_bank = serializers.BooleanField(read_only=True)
    ownership = serializers.SerializerMethodField()
    territory_name = serializers.SerializerMethodField()

    class Meta:
        model = BankAccount
        fields = [
            "source_app",
            "id",
            "unit_id",
            "bank_name",
            "account_no",
            "ifsc_code",
            "branch_name",
            "is_default",
            "is_active",
            "is_org_bank",
            "ownership",
            # R4: whose it is, for the owner's list.
            "territory_name",
        ]
        read_only_fields = fields

    def get_territory_name(self, obj) -> str:
        # The view passes the names (control plane), as for items.
        return self.context.get("territory_names", {}).get(
            obj.territory_id, self.context.get("organisation_name", "")
        )

    def get_ownership(self, obj) -> str:
        return "ORGANIZATION" if obj.territory_id is None else "DEALER"


# ---- Write Serializers (Incoming) -------------------------------------------


class BankAccountWriteSerializer(serializers.Serializer):
    bank_name = serializers.CharField(max_length=255)
    account_no = serializers.CharField(max_length=30)
    ifsc_code = serializers.CharField(max_length=15)
    branch_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    # R4: the OWNER's to choose on a new one (the root: the organisation's).
    territory = serializers.UUIDField(required=False, allow_null=True)
    is_default = serializers.BooleanField(required=False, default=False)
    is_active = serializers.BooleanField(required=False, default=True)
