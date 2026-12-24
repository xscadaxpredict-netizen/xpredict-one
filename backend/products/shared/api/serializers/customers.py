"""
Customers and contact persons, as every app's endpoints send and take them.
"""

from __future__ import annotations

from rest_framework import serializers

from core.organizations.identifiers import is_valid_gstin
from products.shared.models import ADDRESS_PARTS, Contact, Customer
from products.shared.owners import owner_of


def validated_gstin(value: str) -> str:
    """A GSTIN in capitals, shape and check digit checked; blank stays blank."""
    if not value or not value.strip():
        return ""
    gstin = value.strip().upper()
    if not is_valid_gstin(gstin):
        raise serializers.ValidationError(
            "That is not a valid GSTIN. Check it against the registration certificate."
        )
    return gstin


# ---- Read Serializers (Outgoing) --------------------------------------------

#: An address block as the API sends it: Zoho's, attention and phone included.
ADDRESS_BLOCK_PARTS = ("attention", *ADDRESS_PARTS, "phone")


def _address(customer: Customer, kind: str) -> dict:
    return {part: getattr(customer, f"{kind}_{part}") for part in ADDRESS_BLOCK_PARTS}


class ContactSerializer(serializers.ModelSerializer):
    """
    A CONTACT PERSON of a customer (2026-12-01, Zoho Inventory's): the name in
    parts and whole, the ways to reach them, and whether they are the primary.
    `phone` is the number to call (mobile, else work phone).
    """

    name = serializers.CharField(read_only=True)
    phone = serializers.CharField(read_only=True)
    is_primary = serializers.SerializerMethodField()

    class Meta:
        model = Contact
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
        read_only_fields = fields

    def get_is_primary(self, obj: Contact) -> bool:
        return bool(obj.is_primary)


class CustomerSerializer(serializers.ModelSerializer):
    """
    A CUSTOMER, ZOHO INVENTORY'S KIND (the owner, 2026-12-01): Business or
    Individual, its display name (`name`), company name, ways to reach it, GST
    and PAN, payment terms, website, the billing and shipping addresses as
    blocks, and its contact persons -- the primary first.
    """

    billing_address = serializers.SerializerMethodField()
    shipping_address = serializers.SerializerMethodField()
    contacts = serializers.SerializerMethodField()

    class Meta:
        model = Customer
        fields = [
            "source_app",
            "id",
            "customer_type",
            "name",
            "company_name",
            "email",
            "work_phone",
            "mobile",
            "gst_treatment",
            "gstin",
            "place_of_supply",
            "pan",
            "payment_terms",
            "website",
            "billing_address",
            "shipping_address",
            "contacts",
            "created_at",
            # Where a direct quote or order for them will be filed: the form asks
            # for that territory's bank accounts (R4) and AMC types (Q123).
            "territory_id",
        ]
        read_only_fields = fields

    def get_billing_address(self, obj: Customer) -> dict:
        return _address(obj, "billing")

    def get_shipping_address(self, obj: Customer) -> dict:
        return _address(obj, "shipping")

    def get_contacts(self, obj: Customer) -> list[dict]:
        people = sorted(obj.contacts.all(), key=lambda c: (not c.is_primary, c.created_at))
        return ContactSerializer(people, many=True).data


class CustomerRecordSerializer(CustomerSerializer):
    """A customer on Sales -> Customers: the details, and what points at it."""

    owner = serializers.SerializerMethodField()
    enquiry_count = serializers.IntegerField(read_only=True, default=0)
    # Every sales order of its enquiries, any status (2026-11-30: the panel's
    # Sales Orders tab lists them all, so the count matches it).
    order_count = serializers.IntegerField(read_only=True, default=0)
    # WHERE IT IS FILED (2026-11-30): two customers may share a name in two
    # territories, so the list tells them apart by this. The view passes the
    # names (control plane); the root shows the organisation's name.
    territory_name = serializers.SerializerMethodField()

    class Meta(CustomerSerializer.Meta):
        fields = [
            *CustomerSerializer.Meta.fields,
            "updated_at",
            "enquiry_count",
            "order_count",
            "territory_name",
            "owner",
        ]

    def get_territory_name(self, obj: Customer) -> str:
        names = self.context.get("territory_names", {})
        return names.get(obj.territory_id) or self.context.get("organisation_name", "")

    def get_owner(self, obj) -> dict | None:
        return owner_of(self, obj)


class AddressBlockSerializer(serializers.Serializer):
    attention = serializers.CharField(max_length=255, required=False, allow_blank=True)
    street1 = serializers.CharField(max_length=255, required=False, allow_blank=True)
    street2 = serializers.CharField(max_length=255, required=False, allow_blank=True)
    city = serializers.CharField(max_length=100, required=False, allow_blank=True)
    state = serializers.CharField(max_length=100, required=False, allow_blank=True)
    zip_code = serializers.CharField(max_length=20, required=False, allow_blank=True)
    country = serializers.CharField(max_length=100, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)


class ContactPersonWriteSerializer(serializers.Serializer):
    """One row of the customer form's Contact Persons table; `id` for a person kept."""

    id = serializers.UUIDField(required=False, allow_null=True)
    salutation = serializers.CharField(max_length=10, required=False, allow_blank=True)
    first_name = serializers.CharField(max_length=255, allow_blank=True)
    last_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    work_phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    mobile = serializers.CharField(max_length=20, required=False, allow_blank=True)
    designation = serializers.CharField(max_length=100, required=False, allow_blank=True)
    department = serializers.CharField(max_length=100, required=False, allow_blank=True)
    is_primary = serializers.BooleanField(required=False, default=False)


class CustomerWriteSerializer(serializers.Serializer):
    """
    New Customer / Edit customer. Shape and length only: "a display name is
    required", "one per name per territory", the GSTIN rules and the choices
    are the services'. The address blocks come back FLAT (`billing_city`, ...),
    as the services take them. `contact_persons`, when sent, is the whole list.
    """

    owner_user_id = serializers.UUIDField(required=False, allow_null=True)
    customer_type = serializers.CharField(max_length=10, required=False)
    name = serializers.CharField(max_length=255, allow_blank=True)
    company_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    work_phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    mobile = serializers.CharField(max_length=20, required=False, allow_blank=True)
    gst_treatment = serializers.CharField(max_length=24, required=False, allow_blank=True)
    gstin = serializers.CharField(max_length=15, required=False, allow_blank=True)
    place_of_supply = serializers.CharField(max_length=100, required=False, allow_blank=True)
    pan = serializers.CharField(max_length=10, required=False, allow_blank=True)
    payment_terms = serializers.CharField(max_length=16, required=False, allow_blank=True)
    website = serializers.CharField(max_length=200, required=False, allow_blank=True)
    billing_address = AddressBlockSerializer(required=False)
    shipping_address = AddressBlockSerializer(required=False)
    contact_persons = ContactPersonWriteSerializer(many=True, required=False)

    def validate_gstin(self, value: str) -> str:
        return validated_gstin(value)

    def validate(self, attrs: dict) -> dict:
        for kind in ("billing", "shipping"):
            block = attrs.pop(f"{kind}_address", None)
            if block is not None:
                attrs.update({f"{kind}_{part}": value for part, value in block.items()})
        return attrs
