"""
The rules for customers and their contact persons. Every app that adds or edits one calls these.
"""

from __future__ import annotations

import uuid

from django.db import IntegrityError

from config.transactions import tenant_atomic
from core.organizations.identifiers import is_valid_gstin, is_valid_pan
from products.shared.exceptions import CustomerNameTakenError
from products.shared.models import (
    ADDRESS_PARTS,
    GSTIN_TREATMENTS,
    Contact,
    Customer,
    CustomerType,
    GstTreatment,
    PaymentTerms,
)
from products.shared.owners import OWNER_FIELD, set_owner
from shared.exceptions import ConflictError, InvalidInputError, not_found


def get_or_create_customer(
    *, territory_id: uuid.UUID, name: str, actor_user_id: uuid.UUID, defaults: dict
) -> Customer:
    """
    The dealership's customer with this name (case-insensitive), created if new.

    Two requests creating the same new name at once both miss the lookup; the
    unique constraint (territory_id, name) lets only one insert win, and the other
    falls back to reading the row the winner wrote.
    """
    existing = Customer.objects.filter(territory_id=territory_id, name__iexact=name).first()
    if existing:
        return existing
    # A COLLEAGUE'S CUSTOMER OF THIS NAME, which the people test hides (C72
    # piece 4): still one customer per name per territory (the owner,
    # 2026-11-28), so refuse -- naming nothing but the name the person typed.
    _assert_customer_name_free(territory_id=territory_id, name=name)
    try:
        with tenant_atomic():
            return Customer.objects.create(
                territory_id=territory_id, name=name, created_by_user_id=actor_user_id, **defaults
            )
    except IntegrityError:
        existing = Customer.objects.filter(territory_id=territory_id, name__iexact=name).first()
        if existing:
            return existing
        raise


# THE CUSTOMER, ZOHO INVENTORY'S KIND (the owner, 2026-12-01): what New / Edit
# Customer may set besides its contact persons. Anything else is not the
# screen's to change.
CUSTOMER_FIELDS = (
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
    *(
        f"{kind}_{part}"
        for kind in ("billing", "shipping")
        for part in ("attention", *ADDRESS_PARTS, "phone")
    ),
)

#: What a contact person carries (Zoho Inventory's "Contact Persons").
CONTACT_FIELDS = (
    "salutation",
    "first_name",
    "last_name",
    "email",
    "work_phone",
    "mobile",
    "designation",
    "department",
)

_CUSTOMER_CHOICES = {
    "customer_type": CustomerType,
    "gst_treatment": GstTreatment,
    "payment_terms": PaymentTerms,
}


def _clean_customer_fields(fields: dict) -> dict:
    """Trimmed, the codes upper-cased, the choices checked; other keys dropped."""
    cleaned = {
        key: (value or "").strip() for key, value in fields.items() if key in CUSTOMER_FIELDS
    }
    for key in ("gstin", "pan"):
        if key in cleaned:
            cleaned[key] = cleaned[key].upper()
    for key, choices in _CUSTOMER_CHOICES.items():
        value = cleaned.get(key)
        allowed = set(choices.values) if key == "customer_type" else {"", *choices.values}
        if value is not None and value not in allowed:
            raise InvalidInputError(message=f"Unknown {key.replace('_', ' ')}: {value}.")
    return cleaned


def _assert_tax_details(customer: Customer) -> None:
    """
    A registered or SEZ customer has its GSTIN (Zoho asks for it with those
    treatments); a GSTIN or PAN given has the right shape.
    """
    if customer.gst_treatment in GSTIN_TREATMENTS and not customer.gstin:
        raise InvalidInputError(
            message=f"A customer with GST treatment “{customer.get_gst_treatment_display()}” "
            "needs its GSTIN."
        )
    if customer.gstin and not is_valid_gstin(customer.gstin):
        raise InvalidInputError(message=f"{customer.gstin} is not a valid GSTIN.")
    if customer.pan and not is_valid_pan(customer.pan):
        raise InvalidInputError(message=f"{customer.pan} is not a valid PAN.")


def _assert_customer_name_free(
    *, territory_id: uuid.UUID, name: str, except_id: uuid.UUID | None = None
) -> None:
    """
    One customer per DISPLAY NAME per territory, ignoring case (the enquiry
    form's rule too; kept for the Customer, the owner, 2026-12-01).

    `all_territories`, ON PURPOSE: the clash is with EVERY customer at that
    territory, including a colleague's the people test hides (C72 piece 4; the
    owner, 2026-11-28). The refusal says only that the name is taken there.
    """
    clash = Customer.all_territories.filter(territory_id=territory_id, name__iexact=name)
    if except_id:
        clash = clash.exclude(id=except_id)
    if clash.exists():
        raise CustomerNameTakenError(name)


def _save_contact_persons(customer: Customer, persons, actor_user_id: uuid.UUID) -> None:
    """
    THE CUSTOMER'S PEOPLE BECOME EXACTLY `persons` (Zoho's Contact Persons
    table): a row with an `id` edits that person, one without adds a person, a
    person left out is removed. Each needs a first name. ONE IS THE PRIMARY --
    the one marked, else the first.

    Removing somebody an asset or a request names is refused by name (those
    point at the person, PROTECT); an enquiry that named them falls back to the
    primary.
    """
    persons = list(persons or [])
    existing = {str(person.id): person for person in customer.contacts.all()}
    kept: list[Contact] = []
    for row in persons:
        values = {
            key: (row.get(key) or "").strip() for key in CONTACT_FIELDS if key in row
        }
        person_id = str(row.get("id") or "")
        if person_id:
            person = existing.get(person_id)
            if person is None:
                raise not_found("Contact person")
        else:
            person = Contact(
                customer=customer,
                territory_id=customer.territory_id,
                created_by_user_id=actor_user_id,
            )
        for key, value in values.items():
            setattr(person, key, value)
        if not person.first_name:
            raise InvalidInputError(message="Every contact person needs a first name.")
        person.is_primary = bool(row.get("is_primary")) or None
        kept.append(person)

    kept_ids = {str(person.id) for person in kept if person.pk and str(person.id) in existing}
    for person_id, person in existing.items():
        if person_id in kept_ids:
            continue
        if person.assets(manager="all_territories").exists():
            raise ConflictError(
                code="contact_has_assets",
                message=f"An asset names {person.name} as its contact, so they cannot be "
                "removed. Change that asset first.",
            )
        if person.service_requests(manager="all_territories").exists():
            raise ConflictError(
                code="contact_has_requests",
                message=f"A service request names {person.name} as its contact, so they "
                "cannot be removed. Change that request first.",
            )
        person.delete()

    # One primary: the one marked (the first marked, if several), else the first.
    primary = next((person for person in kept if person.is_primary), kept[0] if kept else None)
    # Clear every flag first, so the unique pair never sees two primaries.
    Contact.all_territories.filter(customer=customer).update(is_primary=None)
    for person in kept:
        person.is_primary = True if person is primary else None
        person.updated_by_user_id = actor_user_id
        person.save()


@tenant_atomic
def create_customer(
    *,
    territory_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    contact_persons=(),
    **fields,
) -> Customer:
    """
    Sales -> Customers -> New Customer, filed at `territory_id`: a Business or
    an Individual, with its contact persons (the first is the primary unless
    another is marked).
    """
    owner = fields.pop(OWNER_FIELD, None)
    cleaned = _clean_customer_fields(fields)
    name = cleaned.get("name", "")
    if not name:
        raise InvalidInputError(message="A customer needs a display name.")
    _assert_customer_name_free(territory_id=territory_id, name=name)
    customer = Customer(territory_id=territory_id, created_by_user_id=actor_user_id, **cleaned)
    set_owner(customer, owner)
    _assert_tax_details(customer)
    try:
        with tenant_atomic():
            customer.save()
    except IntegrityError:
        # The same name created at the same moment by somebody else.
        raise CustomerNameTakenError(name) from None
    _save_contact_persons(customer, contact_persons, actor_user_id)
    return customer


@tenant_atomic
def update_customer(
    *,
    customer_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    contact_persons=None,
    **fields,
) -> Customer:
    """
    Sales -> Customers -> Edit. Changes the customer (and, when sent, its
    contact persons) only: enquiries, quotes and orders keep the details they
    were written with -- they are snapshots, on purpose -- and documents keep
    the payment terms they were made with.
    """
    customer = Customer.objects.filter(id=customer_id).first()
    if not customer:
        raise not_found("Customer")
    set_owner(customer, fields.pop(OWNER_FIELD, None))
    cleaned = _clean_customer_fields(fields)
    if "name" in cleaned:
        if not cleaned["name"]:
            raise InvalidInputError(message="A customer needs a display name.")
        _assert_customer_name_free(
            territory_id=customer.territory_id, name=cleaned["name"], except_id=customer.id
        )
    for key, value in cleaned.items():
        setattr(customer, key, value)
    _assert_tax_details(customer)
    customer.updated_by_user_id = actor_user_id
    try:
        with tenant_atomic():
            customer.save()
    except IntegrityError:
        raise CustomerNameTakenError(cleaned.get("name", customer.name)) from None
    if contact_persons is not None:
        _save_contact_persons(customer, contact_persons, actor_user_id)
    return customer


def get_contact(contact_id: uuid.UUID | str | None) -> Contact | None:
    """
    A contact person the person may see: one of a customer they may see (a
    contact person is seen with its customer). Anything else is not found.
    """
    if not contact_id:
        return None
    contact = (
        Contact.objects.select_related("customer")
        .filter(id=contact_id, customer__in=Customer.objects.all())
        .first()
    )
    if contact is None:
        raise not_found("Contact")
    return contact


def get_customer(customer_id: uuid.UUID | str | None) -> Customer | None:
    if not customer_id:
        return None
    customer = Customer.objects.filter(id=customer_id).first()
    if customer is None:
        raise not_found("Customer")
    return customer
