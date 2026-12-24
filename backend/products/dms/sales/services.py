"""
Write logic for Sales.

Every state change goes through a function here --- never through a view, a
serializer, or another module reaching in. This module owns `Enquiry`, so this
is the only place that can enforce its numbering, validation, audit and events
consistently.
"""

from __future__ import annotations

import datetime
import logging
import uuid
from decimal import ROUND_HALF_UP, Decimal

from django.db import IntegrityError
from django.db.models import Count, Q
from django.utils import timezone

from config.transactions import tenant_atomic
from core.organizations.identifiers import (
    GST_STATES,
    gst_state_code,
    is_valid_gstin,
    is_valid_pan,
    is_valid_territory_code,
)
from products.dms.amc_types import amc_type_for_record
from products.dms.numbering import (
    FY_ZONE,
    financial_year_label,
    next_number,
    territory_code,
)
from products.dms.owners import OWNER_FIELD, set_owner
from shared.base_models import NOT_SET, item_place, whole_deal
from shared.exceptions import (
    AuthorizationError,
    ConflictError,
    FieldError,
    InvalidInputError,
    not_found,
)

from .exceptions import (
    CustomerNameTakenError,
    InvalidPackageQuantityError,
    InvalidPaymentAllocationError,
    InvalidStatusMoveError,
    InvoiceCodeNotThreeError,
    InvoiceHasPaymentsError,
    InvoiceNotPayableError,
    ItemCodeTakenError,
    ItemNameTakenError,
    ItemNotForThisTerritoryError,
    OrderNotPackableError,
    PackageAlreadyVoidError,
    PackageCodeNotThreeError,
    PaymentAlreadyVoidError,
    PaymentCodeNotThreeError,
)
from .models import (
    ADDRESS_PARTS,
    GSTIN_TREATMENTS,
    ITEM_UNITS,
    LIVE_INVOICE_STATUSES,
    LIVE_ORDER_STATUSES,
    PAYABLE_INVOICE_STATUSES,
    WON_ORDER_STATUSES,
    AgentPayout,
    AgentPayoutAttachment,
    BankAccount,
    ConfirmedSite,
    Contact,
    Customer,
    CustomerType,
    DepositKind,
    Enquiry,
    EnquiryStatus,
    Followup,
    GstTreatment,
    Invoice,
    InvoiceItem,
    InvoiceStatus,
    ItemType,
    Package,
    PackageItem,
    PackageStatus,
    PaymentAllocation,
    PaymentAttachment,
    PaymentMode,
    PaymentReceived,
    PaymentStatus,
    PaymentTerms,
    ProductCatalog,
    Quotation,
    QuotationItem,
    QuotationStatus,
    QuoteType,
    SalesDocument,
    SalesOrder,
    SalesOrderItem,
    SalesOrderStatus,
    SalesStatusChange,
    TaxMode,
    TechnoCommercialDocument,
    bank_accounts_at_q,
    item_fits,
    quote_today,
)
from .selectors import party_sites, visible_orders_q, visible_quotes_q

logger = logging.getLogger(__name__)


def _get_or_create_customer(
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


def _get_contact(contact_id: uuid.UUID | str | None) -> Contact | None:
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


def _get_customer(customer_id: uuid.UUID | str | None) -> Customer | None:
    if not customer_id:
        return None
    customer = Customer.objects.filter(id=customer_id).first()
    if customer is None:
        raise not_found("Customer")
    return customer


def _assert_party(customer: Customer | None, contact: Contact | None) -> None:
    """
    AN ENQUIRY IS FOR A CUSTOMER (the owner, 2026-12-01), and may name one of
    its contact persons.
    """
    if customer is None:
        raise InvalidInputError(message="Choose the customer this enquiry is for.")
    if contact is not None and contact.customer_id != customer.id:
        raise InvalidInputError(
            message=f"{contact.name} is not a contact person of {customer.name}.",
            contact_id=str(contact.id),
        )


@tenant_atomic
def create_enquiry(
    *,
    territory_id: uuid.UUID,
    created_by_user_id: uuid.UUID,
    customer_id: uuid.UUID | None = None,
    customer_name: str = "",
    contact_id: uuid.UUID | None = None,
    remarks: str = "",
    followup_remarks: str | None = "",
    followup_next_date: str | None = None,
    agent_id: uuid.UUID | None = None,
    agent_name: str = "",
    lead_fee: float = 0,
    owner_user_id: uuid.UUID | None = None,
) -> Enquiry:
    """
    Record a new enquiry, and its initial followup.

    FOR A CUSTOMER (the owner, 2026-12-01). The customer is picked
    (`customer_id`) or named (`customer_name`: the customer of that display name
    at the territory, made -- as a Business -- if new); one of its contact
    persons may be picked (`contact_id`), and a contact picked alone brings its
    customer.
    """
    clean_name = (customer_name or "").strip()
    contact = _get_contact(contact_id)

    if customer_id:
        # Any customer the person may see (2026-11-27): their territory and
        # everything below it. The manager applies that wall, so another
        # dealership's customer is "not found", as on every other record. The
        # customer may sit elsewhere in the person's area than the enquiry.
        customer = Customer.objects.filter(id=customer_id).first()
        if not customer:
            raise not_found("Customer")
    elif clean_name:
        customer = _get_or_create_customer(
            territory_id=territory_id,
            name=clean_name,
            actor_user_id=created_by_user_id,
            defaults={},
        )
    else:
        customer = contact.customer if contact is not None else None
    _assert_party(customer, contact)

    lead_fee_status = "DUE" if lead_fee and float(lead_fee) > 0 else "NONE"
    enquiry = Enquiry.objects.create(
        territory_id=territory_id,
        enquiry_no=_generate_enquiry_number(territory_id),
        created_by_user_id=created_by_user_id,
        owner_user_id=owner_user_id or created_by_user_id,
        customer=customer,
        contact=contact,
        remarks=remarks,
        status=EnquiryStatus.OPEN,
        agent_id=agent_id,
        agent_name=agent_name,
        lead_fee=lead_fee,
        lead_fee_status=lead_fee_status,
    )
    _record_change(
        enquiry=enquiry,
        document=SalesDocument.ENQUIRY,
        document_id=enquiry.id,
        from_status="",
        to_status=EnquiryStatus.OPEN,
        actor_user_id=created_by_user_id,
    )

    if followup_remarks or followup_next_date:
        Followup.objects.create(
            enquiry=enquiry,
            created_by_user_id=created_by_user_id,
            remarks=followup_remarks or "",
            next_followup_date=followup_next_date if followup_next_date else None,
        )

    return enquiry


# What Edit enquiry may change besides the customer.
ENQUIRY_EDITABLE = ("remarks", "agent_id", "agent_name", "lead_fee")


@tenant_atomic
def update_enquiry(
    *,
    enquiry_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    **updates,
) -> Enquiry:
    """
    Update general fields on an enquiry. A new `customer_id` re-points it to
    another customer the person may see (its name is the customer's).
    """
    enquiry = Enquiry.objects.filter(id=enquiry_id).first()
    if not enquiry:
        raise not_found("Enquiry")
    set_owner(enquiry, updates.pop(OWNER_FIELD, None))

    # Sent at all (even null) sets it; left out keeps it.
    customer_given = "customer_id" in updates
    customer_id = updates.pop("customer_id", None)
    contact_given = "contact_id" in updates
    contact_id = updates.pop("contact_id", None)
    if (
        customer_given
        and str(customer_id or "") != str(enquiry.customer_id or "")
        and _has_won_order(enquiry)
    ):
        # A WON ENQUIRY KEEPS ITS CUSTOMER (the owner, 2026-11-27): its order
        # reads the customer through it, so changing it would hand the order,
        # its service history and its AMC to somebody else.
        raise ConflictError(
            code="customer_locked",
            message="This enquiry has a confirmed sales order, so its customer cannot change. "
            "Void the order first.",
        )
    if customer_given:
        customer = _get_customer(customer_id)
        if customer != enquiry.customer:
            enquiry.customer = customer
            # A contact person of the old customer is not one of the new one's.
            if not contact_given and enquiry.contact and enquiry.contact.customer_id != customer.id:
                enquiry.contact = None
    if contact_given:
        enquiry.contact = _get_contact(contact_id)
    _assert_party(enquiry.customer, enquiry.contact)

    for key, value in updates.items():
        if key not in ENQUIRY_EDITABLE:
            continue  # nothing else is the edit form's to change
        setattr(enquiry, key, value)

    enquiry.updated_by_user_id = actor_user_id
    enquiry.save()
    # ITS QUOTES ARE FOR ITS CUSTOMER (2026-12-02): they carry the customer and
    # contact themselves now, kept in step here as they used to be read through
    # the enquiry. Their printed "To" block is a snapshot and is not touched.
    # EVERY quote of the enquiry, also those the caller does not see (step 2).
    with whole_deal():
        Quotation.objects.filter(enquiry=enquiry).update(
            customer=enquiry.customer, contact=enquiry.contact
        )
        TechnoCommercialDocument.objects.filter(quotation__enquiry=enquiry).update(
            customer=enquiry.customer
        )
    return enquiry


def _has_won_order(enquiry: Enquiry) -> bool:
    """Whether ANY order of the enquiry is won -- read whole, not through the caller's view."""
    with whole_deal():
        return SalesOrder.objects.filter(
            enquiry=enquiry, status__in=WON_ORDER_STATUSES
        ).exists()


@tenant_atomic
def delete_enquiry(*, enquiry_id: uuid.UUID) -> None:
    """
    Delete an enquiry that never became a sale. Refused once it has a confirmed
    or void sales order (both are records), or money recorded against it; its
    draft orders, quotes, follow-ups and status history go with it.
    """
    enquiry = _locked_enquiry(enquiry_id)
    # THE WHOLE DEAL from here (who-sees-what step 2): its orders, quotes,
    # payouts and follow-ups are counted and deleted whoever's view they are in
    # -- the caller may delete the enquiry, and what it holds goes with it.
    with whole_deal():
        _delete_whole_enquiry(enquiry)


def _delete_whole_enquiry(enquiry: Enquiry) -> None:
    if SalesOrder.objects.filter(enquiry=enquiry).exclude(
        status=SalesOrderStatus.DRAFT
    ).exists():
        raise ConflictError(
            code="has_sales_order",
            message="This enquiry has a confirmed or void sales order on record, "
            "so it cannot be deleted.",
        )

    # Payment records cascade with their quote / enquiry (AgentPayout FKs are
    # CASCADE), so deleting would silently destroy records of money paid out.
    if (
        AgentPayout.objects.filter(quotation__enquiry=enquiry).exists()
        or enquiry.lead_fee_payouts.exists()
    ):
        raise ConflictError(
            code="has_payments",
            message=(
                "Cannot delete this enquiry because agent commission or lead-fee "
                "payments are recorded against it."
            ),
        )

    # Draft orders first, then quotes: each PROTECTs what it points at.
    SalesOrder.objects.filter(enquiry=enquiry).delete()
    Quotation.objects.filter(enquiry=enquiry).delete()
    # A site is made only by a confirmed order, refused above; this clears any
    # left from before sales orders existed, which has no field records then.
    ConfirmedSite.all_territories.filter(enquiry=enquiry, is_active=False).delete()
    Followup.objects.filter(enquiry=enquiry).delete()
    enquiry.delete()


@tenant_atomic
def add_followup(
    *,
    enquiry_id: uuid.UUID,
    actor_user_id: uuid.UUID | None = None,
    remarks: str = "",
    next_followup_date: str | None = None,
) -> Enquiry:
    enquiry = Enquiry.objects.filter(id=enquiry_id).first()
    if not enquiry:
        raise not_found("Enquiry")

    Followup.objects.create(
        enquiry=enquiry,
        created_by_user_id=actor_user_id,
        remarks=remarks or "",
        next_followup_date=next_followup_date if next_followup_date else None,
    )
    return enquiry


@tenant_atomic
def update_followup(
    *,
    enquiry_id: uuid.UUID,
    followup_id: uuid.UUID,
    remarks: str | None = None,
    next_followup_date: str | None = None,
) -> Enquiry:
    enquiry = Enquiry.objects.filter(id=enquiry_id).first()
    if not enquiry:
        raise not_found("Enquiry")

    followup = Followup.objects.filter(id=followup_id, enquiry=enquiry).first()
    if not followup:
        raise not_found("Followup")

    if remarks is not None:
        followup.remarks = remarks
    if next_followup_date is not None:
        followup.next_followup_date = next_followup_date if next_followup_date else None
    followup.save()

    return enquiry


@tenant_atomic
def delete_followup(
    *,
    enquiry_id: uuid.UUID,
    followup_id: uuid.UUID,
) -> Enquiry:
    enquiry = Enquiry.objects.filter(id=enquiry_id).first()
    if not enquiry:
        raise not_found("Enquiry")

    Followup.objects.filter(id=followup_id, enquiry=enquiry).delete()
    return enquiry


#: Agent / channel-partner commission applies to STANDARD quotes only; an AMC
#: never carries one (owner, 2026-11-13). Spares quotes, which carried none,
#: became STANDARD on 2026-11-27 (`0024`).
COMMISSION_QUOTE_TYPES = frozenset({QuoteType.STANDARD})

_NO_COMMISSION = {
    "agent_name": "",
    "commission_type": "PERCENTAGE",
    "commission_rate": 0,
    "commission_amount": 0,
}


def _drop_commission_unless_allowed(quote_data: dict, quote_type: str) -> None:
    """
    Clear the commission fields of a quote type that may not carry one.

    The quote builder already hides the agent section for these types, but the
    rule lives here so no other caller can create a payable commission on an
    AMC quote.
    """
    if quote_type not in COMMISSION_QUOTE_TYPES:
        quote_data.update(_NO_COMMISSION)


def _locked_base_price(item: dict, previous_prices: dict) -> Decimal:
    """
    THE BASE PRICE OF A CATALOGUE ITEM IS NOT THE QUOTE-MAKER'S TO SET. It
    comes from the product catalogue; whoever builds the quote sets only the
    margin. Whatever the client sent for a catalogue item is ignored.

    - Editing a quote keeps the price that product already had on this quote,
      so a catalogue price change never re-prices a quote already sent.
    - A product new to the quote takes today's catalogue price.
    - A custom line (no product) has no catalogue price, so the typed price
      stands.
    """
    product_id = item.get("product_id")
    if not product_id:
        return item.get("base_price", 0)
    if product_id in previous_prices:
        return previous_prices[product_id]
    # Items the person may see (2026-11-27; was `all_units`, a name the territory
    # rename removed, so a catalogue line crashed every save).
    product = ProductCatalog.objects.filter(id=product_id, is_active=True).first()
    if product is None:
        raise InvalidInputError(
            message="A product on this quote no longer exists in the catalogue. "
            "Pick it again or remove the line.",
            product_id=str(product_id),
        )
    return product.base_price


def _line_item_name(item: dict, index: int) -> str:
    """
    A line's ITEM NAME, from the item it picks (2026-12-02) -- never the
    client's. A line with no item needs a description (the description is
    otherwise optional, the owner).
    """
    product_id = item.get("product_id")
    if product_id:
        # Checked (`assert_lines_fit`) or already on the record (R3): read as it is.
        product = ProductCatalog.all_territories.filter(id=product_id).only("name").first()
        if product:
            return product.name[:255]
    if not (item.get("description") or "").strip():
        raise InvalidInputError(
            message=f"Line {index + 1}: pick an item or type a description.", line=index + 1
        )
    return ""


def _line_unit(item: dict) -> str:
    """A quote line's unit: the one typed on the line, else its item's, else none."""
    if item.get("unit"):
        return str(item["unit"])[:20]
    product_id = item.get("product_id")
    if product_id:
        product = ProductCatalog.all_territories.filter(id=product_id).only("unit").first()
        if product:
            return product.unit
    return ""


_NO_AMC_TYPE = {"amc_type": "", "amc_type_id": None}


def _amc_type_fields(type_id, territory_id, *, current=None) -> dict:
    """
    AN AMC QUOTE'S OR ORDER'S TYPE (Q123, the owner 2026-12-19): one that fits
    the record's territory (`amc_type_for_record()`), its name copied as of this
    save. `current`: the record being edited, which may keep the type it has --
    and, named before the types were the organisation's own, keeps that wording
    when none is picked.
    """
    if not type_id and current is not None and current.amc_type:
        return {"amc_type": current.amc_type, "amc_type_id": current.amc_type_id}
    plan_type = amc_type_for_record(
        type_id, territory_id, kept_id=current.amc_type_id if current is not None else None
    )
    return {"amc_type": plan_type.name, "amc_type_id": plan_type.id}


def amc_type_use() -> dict[uuid.UUID, tuple[int, int]]:
    """
    How many quotations and sales orders name each AMC type, every territory's
    (counts, not the records): a type in use is not deleted, and Masters -> AMC
    Types says so. A type nothing names is not in it.
    """
    with whole_deal():
        quotes, orders = (
            dict(
                model.objects.exclude(amc_type_id=None)
                .order_by()
                .values_list("amc_type_id")
                .annotate(Count("id"))
            )
            for model in (Quotation, SalesOrder)
        )
    return {key: (quotes.get(key, 0), orders.get(key, 0)) for key in {*quotes, *orders}}


@tenant_atomic
def save_quotation(
    *,
    enquiry_id: uuid.UUID | None,
    actor_user_id: uuid.UUID,
    quote_data: dict,
    existing_quote_id: uuid.UUID | None = None,
) -> Quotation:
    """
    Save a quote: "Save as Draft" (`status` DRAFT) or "Save and Send" (SENT).
    The status is the server's. ONLY A DRAFT IS EDITED (2026-11-30): a sent
    quote is what the customer holds, so changing it is `revise_quotation()`;
    a confirmed, rejected or revised one, or one with a sales order, is not
    edited either.

    MADE FROM AN ENQUIRY (`enquiry_id`): it is for the enquiry's customer and
    contact, its reference is the enquiry's number, and the enquiry's status
    follows (`sync_enquiry_status`). WITH NO ENQUIRY (the owner, 2026-12-02,
    Zoho's way): `customer_id` (required) and `contact_id` (one of that
    customer's people, optional) come with the form, and `reference_no` is
    whatever was typed. A quote never moves between the two.
    """
    owner = quote_data.pop(OWNER_FIELD, None)
    customer_id = quote_data.pop("customer_id", None)
    contact_id = quote_data.pop("contact_id", None)
    typed_reference = (quote_data.pop("reference_no", None) or "").strip() or None
    if enquiry_id is not None:
        # Saving over a quote: the QUOTE must be the caller's to see, and its
        # deal is locked through it (piece 2-0). A new quote: the enquiry must be.
        enquiry = (
            _locked_quote(enquiry_id, existing_quote_id)[1]
            if existing_quote_id
            else _locked_enquiry(enquiry_id)
        )
        customer, contact = enquiry.customer, enquiry.contact
        reference_no = enquiry.enquiry_no or None
    else:
        enquiry = None
        customer = _get_customer(customer_id)
        if customer is None:
            raise InvalidInputError(message="Choose the customer this quote is for.")
        contact = _get_contact(contact_id)
        if contact is not None and contact.customer_id != customer.id:
            raise InvalidInputError(message="That contact person is not one of this customer's.")
        reference_no = typed_reference

    requested = quote_data.pop("status", QuotationStatus.DRAFT)
    if requested not in (QuotationStatus.DRAFT, QuotationStatus.SENT):
        raise InvalidInputError(message="A quote is saved as a draft or sent.", status=requested)
    quote_type = quote_data.get("type")
    if quote_type not in QuoteType.values:
        raise InvalidInputError(message="Unknown quote type.", quote_type=quote_type)
    # AMC details belong to an AMC quote only.
    amc_type_id = quote_data.pop("amc_type_id", None)
    quote_data["service_interval"] = (
        (quote_data.get("service_interval") or "") if quote_type == QuoteType.AMC else ""
    )

    from_details = quote_data.pop("from_details")
    to_details = quote_data.pop("to_details")
    items_data = quote_data.pop("items")

    # THE NAME IS THE CUSTOMER'S. A quote cannot be addressed to somebody else
    # by editing a text box; to change the customer, change the enquiry (or,
    # with no enquiry, pick another customer).
    to_details["company_name"] = enquiry.party_name if enquiry is not None else customer.name
    # Where the quote lives: its enquiry's territory, else its customer's.
    home_territory_id = enquiry.territory_id if enquiry is not None else customer.territory_id

    # Resolve sender company name and details if missing or empty
    if not from_details.get("company_name"):
        from core.organizations.models import Territory
        # The sender is the territory the quote lives at -- the root
        # (the head office) shows the organisation's name (`display_name`).
        effective_unit_id = home_territory_id
        if effective_unit_id:
            try:
                unit = (
                    Territory.objects.using("default")
                    .select_related("organization")
                    .filter(id=effective_unit_id)
                    .first()
                )
                if unit:
                    from_details["company_name"] = unit.display_name
                    if not from_details.get("address"):
                        parts = [unit.city, unit.state, unit.postal_code]
                        from_details["address"] = ", ".join(p for p in parts if p)
                    if not from_details.get("phone"):
                        from_details["phone"] = unit.phone or ""
                    if not from_details.get("email"):
                        from_details["email"] = unit.email or ""
                    if not from_details.get("gst"):
                        from_details["gst"] = unit.gstin or ""
                    if not from_details.get("pan"):
                        from_details["pan"] = unit.pan or ""
                    if not from_details.get("contact_person"):
                        from_details["contact_person"] = unit.contact_person or ""
            except Exception:
                # Sender details are a convenience; the quotation still saves without them.
                logger.warning(
                    "Could not load dealership %s for quotation sender details",
                    effective_unit_id,
                    exc_info=True,
                )

    existing = None
    if existing_quote_id:
        existing, _ = _locked_quote(enquiry_id, existing_quote_id)
        if existing.status == QuotationStatus.SENT:
            raise ConflictError(
                code="quote_sent",
                message="A sent quote cannot be edited: revise it. "
                "The customer's copy stays as it was sent.",
            )
        if existing.status != QuotationStatus.DRAFT:
            raise ConflictError(
                code="quote_locked",
                message="A confirmed, rejected or revised quote cannot be edited.",
            )
        if _live_order(quote=existing) is not None:
            raise ConflictError(
                code="quote_has_order",
                message="This quote has a sales order. Edit the order, or delete its draft first.",
            )
        if quote_type != existing.quote_type:
            raise InvalidInputError(
                message="The type of a saved quote cannot be changed. Create a new quote instead.",
                quote_id=str(existing.id),
            )
    else:
        # A new sale on a won enquiry is a new enquiry (recommendation B).
        _assert_enquiry_not_closed(enquiry)

    # R4: the account it prints is one of its own territory's.
    _bank_for_record(
        quote_data.get("selected_bank_id"),
        home_territory_id,
        field="selected_bank_id",
        kept_id=existing.bank_account_id if existing is not None else None,
    )

    quote_data.update(
        _amc_type_fields(amc_type_id, home_territory_id, current=existing)
        if quote_type == QuoteType.AMC
        else _NO_AMC_TYPE
    )

    # THE QUOTE NUMBER IS THE SERVER'S. A saved quote keeps its number; a new one
    # gets the next in sequence. A typed or client-made number is never used.
    quote_data.pop("quote_no", None)

    if existing is not None:
        quote = existing
        quote.reference_no = reference_no
        quote.customer = customer
        quote.contact = contact

        # A legacy non-machine quote whose commission has already been (partly)
        # paid keeps it: wiping the amount would contradict the payouts on record.
        if quote.commission_status not in ("PAID", "PARTIALLY_PAID"):
            _drop_commission_unless_allowed(quote_data, quote_data.get("type", quote.quote_type))

        # Update quote fields
        for key, value in quote_data.items():
            if key == "selected_bank_id":
                quote.bank_account_id = value
            elif key == "type":
                quote.quote_type = value
            else:
                setattr(quote, key, value)

        # Update snapshot address fields
        for key, value in from_details.items():
            setattr(quote, f"from_{key}", value)
        for key, value in to_details.items():
            setattr(quote, f"to_{key}", value)

        if quote.commission_amount and float(quote.commission_amount) > 0:
            if quote.commission_status in ("NONE", ""):
                # Payable only once its sales order is confirmed.
                quote.commission_status = "PENDING"
        elif quote.commission_status != "PAID":
            quote.commission_status = "NONE"

        quote.updated_by_user_id = actor_user_id
        set_owner(quote, owner)
        quote.save()

        # Recreate items (simplest approach for a draft). Remember what each
        # product was priced at on THIS quote first, so editing an old quote
        # does not silently re-price it from today's catalogue.
        previous_prices = {
            i.product_id: i.locked_base_price
            for i in quote.items.all()
            if i.product_id is not None
        }
        quote.items.all().delete()
    else:
        previous_prices = {}
        _drop_commission_unless_allowed(quote_data, quote_data["type"])
        comm_amount = quote_data.get("commission_amount", 0)
        comm_status = "PENDING" if comm_amount and float(comm_amount) > 0 else "NONE"

        quote = Quotation(
            # The quote lives where its enquiry (else its customer) lives
            # (`home_follows`), so it is numbered in that territory's sequence.
            quote_no=_generate_quote_number(home_territory_id, quote_data["type"]),
            enquiry=enquiry,
            customer=customer,
            contact=contact,
            created_by_user_id=actor_user_id,
            bank_account_id=quote_data.pop("selected_bank_id"),
            quote_type=quote_data.pop("type"),
            reference_no=reference_no,
            status=QuotationStatus.DRAFT,
            commission_status=comm_status,
            **quote_data,
        )
        for key, value in from_details.items():
            setattr(quote, f"from_{key}", value)
        for key, value in to_details.items():
            setattr(quote, f"to_{key}", value)
        set_owner(quote, owner)
        quote.save()
        _record_change(
            enquiry=enquiry,
            customer=customer,
            document=SalesDocument.QUOTATION,
            document_id=quote.id,
            from_status="",
            to_status=QuotationStatus.DRAFT,
            actor_user_id=actor_user_id,
        )

    # R3: an item new to this quote fits the territory the quote is filed at.
    assert_lines_fit(
        [item.get("product_id") for item in items_data],
        quote.territory_id,
        kept=previous_prices.keys(),
    )
    for index, item in enumerate(items_data):
        item["base_price"] = _locked_base_price(item, previous_prices)
        QuotationItem.objects.create(
            quotation=quote,
            product_id=item.get("product_id"),
            item_name=_line_item_name(item, index),
            description=item.get("description", ""),
            hsn_code=item.get("hsn", ""),
            # The item's unit as the line was written (Items, 2026-11-27).
            unit=_line_unit(item),
            locked_base_price=item.get("base_price", 0),
            locked_margin=item.get("margin", 0),
            locked_gst_rate=item.get("gst_rate", 18),
            quantity=item.get("quantity", 1),
            created_by_user_id=actor_user_id,
        )

    # "Save and Send" sends the draft -- and its validity starts (2026-11-30).
    if requested == QuotationStatus.SENT and quote.status == QuotationStatus.DRAFT:
        _stamp_validity(quote)
        _move(quote, QuotationStatus.SENT, actor_user_id=actor_user_id)
    sync_enquiry_status(enquiry, actor_user_id=actor_user_id)
    return quote


def seller_details(territory_id: uuid.UUID) -> dict:
    """
    WHO SELLS, from the territory a document lives at (its "from" block): the
    root (the head office) shows the organisation's name. A quote keeps its own
    copy of this; a DIRECT sales order (2026-12-02), which has no quote, reads
    it here. Empty when the territory cannot be read.
    """
    from core.organizations.models import Territory

    empty = {"company_name": "", "address": "", "state": "", "phone": "", "email": "",
             "gst": "", "pan": ""}
    unit = (
        Territory.objects.using("default")
        .select_related("organization")
        .filter(id=territory_id)
        .first()
    )
    if unit is None:
        return empty
    return {
        "company_name": unit.display_name,
        "address": ", ".join(p for p in [unit.city, unit.state, unit.postal_code] if p),
        "state": unit.state or "",
        "phone": unit.phone or "",
        "email": unit.email or "",
        "gst": unit.gstin or "",
        "pan": unit.pan or "",
    }


def _stamp_validity(quote: Quotation) -> None:
    """
    THE DAY IT IS SENT IS ITS DATE (the owner, 2026-11-30): validity counts
    from it, never from the day the draft was started. Stored once; marking a
    rejected quote sent again keeps them -- fresh dates are a revision's.
    """
    quote.sent_on = quote_today()
    quote.valid_until = quote.sent_on + datetime.timedelta(days=quote.validity_days)
    quote.save(update_fields=["sent_on", "valid_until", "updated_at"])


def _quotation_dependencies(enquiry: Enquiry | None, quote: Quotation) -> dict:
    """What hangs off a quote, counted WHOLE -- also what the caller cannot see (step 2)."""
    with whole_deal():
        return _count_quotation_dependencies(enquiry, quote)


def _count_quotation_dependencies(enquiry: Enquiry | None, quote: Quotation) -> dict:
    # The old Site Services' visits went on 2026-12-16 (the owner): an AMC's
    # service is SMS's AMC Plans now, which do not hang off the quote.
    deps = {
        "quote_type": quote.quote_type,
        "is_confirmed": quote.status == QuotationStatus.CONFIRMED,
        "techno_commercial_documents": quote.techno_commercial_documents.count(),
        "commission_payouts": quote.payouts.count(),
        "blocked_reason": None,
    }

    # Hard stops. Payout records cascade with the quote (AgentPayout FK is
    # CASCADE), so deleting would silently destroy records of money paid out.
    if deps["commission_payouts"]:
        deps["blocked_reason"] = (
            "Commission payments are recorded against this quotation, "
            "so it cannot be deleted."
        )
    # AN EARLIER VERSION IS A RECORD (2026-11-30): what the customer was sent.
    # Only the latest version may go, which brings the one before it back.
    elif quote.status == QuotationStatus.REVISED:
        deps["blocked_reason"] = (
            "This is an earlier version of a revised quote and stays on record. "
            "Delete the latest version instead."
        )
    # A quote with a sales order on record -- draft, confirmed or void -- stays:
    # the order points at it. Delete the draft first; the others are records.
    elif quote.sales_orders.exists():
        deps["blocked_reason"] = (
            "This quotation has a sales order. Delete the draft order first; "
            "a confirmed or void order keeps its quote."
        )

    deps["has_dependents"] = bool(
        deps["is_confirmed"] or deps["techno_commercial_documents"]
    )
    return deps


def quotation_dependencies(*, enquiry_id: uuid.UUID | None, quote_id: uuid.UUID) -> dict:
    """
    What deleting this quotation would affect --- shown before the user confirms.
    `enquiry_id` None: a quote made with no enquiry (2026-12-02).
    """
    # The QUOTE must be the caller's to see (its own people or its enquiry's,
    # `visible_quotes_q()`); its enquiry is then read whoever may see it.
    quote = (
        Quotation.objects.filter(visible_quotes_q())
        .filter(id=quote_id, enquiry_id=enquiry_id)
        .select_related("enquiry")
        .first()
    )
    if not quote:
        raise not_found("Quotation")
    return _quotation_dependencies(quote.enquiry, quote)


@tenant_atomic
def delete_quotation(
    *,
    enquiry_id: uuid.UUID | None,
    quote_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    confirmed: bool = False,
) -> Enquiry | None:
    """
    Delete a quotation, after `quotation_dependencies` has been shown to the user.

    Refused outright (`delete_blocked`) when a dependency cannot be undone or
    must be handled first; refused with `has_dependents` when there are
    dependents the user has not confirmed. On delete, an AMC's upcoming visits
    are cancelled; its past visits and any techno-commercial documents are kept,
    just unlinked. `enquiry_id` None: a quote made with no enquiry.
    """
    quote, enquiry = _locked_quote(enquiry_id, quote_id)

    deps = _quotation_dependencies(enquiry, quote)
    if deps["blocked_reason"]:
        raise ConflictError(code="delete_blocked", message=deps["blocked_reason"])
    if deps["has_dependents"] and not confirmed:
        raise ConflictError(
            code="has_dependents",
            message="This quotation has linked records. Review them and confirm to delete.",
        )

    _record_change(
        enquiry=enquiry,
        customer=quote.customer,
        document=SalesDocument.QUOTATION,
        document_id=quote.id,
        from_status=quote.status,
        to_status="DELETED",
        actor_user_id=actor_user_id,
    )
    previous = quote.revised_from
    quote.delete()
    if previous is not None:
        _restore_revised(previous, deleted=quote, actor_user_id=actor_user_id)
    return sync_enquiry_status(enquiry, actor_user_id=actor_user_id)


def _restore_revised(previous: Quotation, *, deleted: Quotation, actor_user_id) -> None:
    """
    Its revision was deleted, so the version before it is the live one again,
    in the status it had when it was revised (Sent or Rejected, read from the
    history). THE ONLY WAY OUT OF REVISED, which is why it is not in
    `QUOTE_MOVES`: no action on a quote may take a revised one anywhere.
    """
    revised = (
        SalesStatusChange.all_territories.filter(
            document=SalesDocument.QUOTATION,
            document_id=previous.id,
            to_status=QuotationStatus.REVISED,
        )
        .order_by("-created_at")
        .first()
    )
    was = revised.from_status if revised else QuotationStatus.SENT
    if was not in (QuotationStatus.SENT, QuotationStatus.REJECTED):
        was = QuotationStatus.SENT
    previous.status = was
    previous.updated_by_user_id = actor_user_id
    previous.save(update_fields=["status", "updated_by_user_id", "updated_at"])
    _record_change(
        enquiry=previous.enquiry,
        customer=previous.customer,
        document=SalesDocument.QUOTATION,
        document_id=previous.id,
        from_status=QuotationStatus.REVISED,
        to_status=was,
        actor_user_id=actor_user_id,
        reason=f"Its revision {deleted.quote_no} was deleted.",
    )


def _next_in_series(model, field: str, head: str, territory_id: uuid.UUID, also=()) -> str:
    """`head` + the next 4-digit count among numbers starting with `head`."""
    list(
        model.all_territories.select_for_update()
        .filter(territory_id=territory_id)
        .values_list("id", flat=True)
    )
    max_seq = 0
    for source, column in ((model, field), *also):
        taken = source.all_territories.filter(**{f"{column}__startswith": head})
        for number in taken.values_list(column, flat=True):
            tail = number[len(head):]
            if tail.isdigit():
                max_seq = max(max_seq, int(tail))
    return f"{head}{max_seq + 1:04d}"


# NUMBERS: <PREFIX>/<territory code>/<FY>/<NNNN> -- the helper is DMS's own now
# (`products/dms/numbering.py`, 2026-12-01: Services' requests use it too).
# These names stay for the code and tests that read them here.
_FY_ZONE = FY_ZONE
_financial_year_label = financial_year_label
_territory_code = territory_code
_next_number = next_number


def _generate_enquiry_number(territory_id: uuid.UUID) -> str:
    """ENQ/DLM/26-27/0001, ... -- the enquiry's own number, never changed."""
    return _next_number(Enquiry, "enquiry_no", "ENQ", territory_id)


#: Quote number prefix per quote type (the owner). A prefix is one count: AMC
#: quotes share QT/ with standard quotes (2026-11-26), so they take turns from
#: one sequence. (Spares had SPR/ until they became STANDARD, 2026-11-27; their
#: old SPR/ numbers are kept.)
QUOTE_NUMBER_PREFIX = {
    QuoteType.STANDARD: "QT",
    QuoteType.AMC: "QT",
}


def _generate_quote_number(territory_id: uuid.UUID, quote_type: str) -> str:
    """QT/DLM/26-27/0007, standard and AMC alike: short, sequential, read out."""
    return _next_number(
        Quotation, "quote_no", QUOTE_NUMBER_PREFIX.get(quote_type, "QT"), territory_id
    )


# ============================================================================
# STATUSES (the owner, 2026-11-28): every change is an allowed move, recorded
# ============================================================================
#
# Each document owns its status and changes it only through `_move()`, which
# checks the table below -- a move it does not list is a 409, so a double click
# or a stale screen cannot confirm twice. The ENQUIRY's status is never moved by
# hand: `sync_enquiry_status()` works it out from its quotes and orders at the
# end of every quote / order action, in the same transaction.

#: What each quote status may become. CONFIRMED <-> SENT only through its order.
#: REVISED (2026-11-30) is reached by Revise from Sent or Rejected and left by
#: nothing -- only deleting its revision brings it back (`_restore_revised`).
QUOTE_MOVES = {
    QuotationStatus.DRAFT: {QuotationStatus.SENT},
    QuotationStatus.SENT: {
        QuotationStatus.CONFIRMED,
        QuotationStatus.REJECTED,
        QuotationStatus.REVISED,
    },
    QuotationStatus.REJECTED: {QuotationStatus.SENT, QuotationStatus.REVISED},
    QuotationStatus.CONFIRMED: {QuotationStatus.SENT},
    QuotationStatus.REVISED: set(),
}

#: What each sales order status may become. Void is the end. INVOICED only
#: by issuing its invoice, and back to CONFIRMED only by voiding it (2026-11-30).
ORDER_MOVES = {
    SalesOrderStatus.DRAFT: {SalesOrderStatus.CONFIRMED},
    SalesOrderStatus.CONFIRMED: {SalesOrderStatus.VOID, SalesOrderStatus.INVOICED},
    SalesOrderStatus.INVOICED: {
        SalesOrderStatus.CONFIRMED,
        SalesOrderStatus.PARTIALLY_PAID,
        SalesOrderStatus.PAID,
    },
    SalesOrderStatus.PARTIALLY_PAID: {SalesOrderStatus.INVOICED, SalesOrderStatus.PAID},
    SalesOrderStatus.PAID: {SalesOrderStatus.INVOICED, SalesOrderStatus.PARTIALLY_PAID},
    SalesOrderStatus.VOID: set(),
}

#: What each invoice status may become (2026-11-30). There is no draft.
INVOICE_MOVES = {
    InvoiceStatus.SENT: {InvoiceStatus.VOID},
    InvoiceStatus.VOID: set(),
}

_MOVES = {
    SalesDocument.QUOTATION: QUOTE_MOVES,
    SalesDocument.SALES_ORDER: ORDER_MOVES,
    SalesDocument.INVOICE: INVOICE_MOVES,
}

_DOCUMENT_OF = {
    Quotation: SalesDocument.QUOTATION,
    SalesOrder: SalesDocument.SALES_ORDER,
    Invoice: SalesDocument.INVOICE,
}


def _record_change(
    *,
    enquiry: Enquiry | None,
    document: str,
    document_id: uuid.UUID,
    from_status: str,
    to_status: str,
    actor_user_id: uuid.UUID | None,
    reason: str = "",
    customer: Customer | None = None,
) -> None:
    """
    One line of history. A document made from an enquiry hangs it off the
    enquiry; one with none (a quote made on its own, 2026-12-02) off `customer`.
    """
    SalesStatusChange.objects.create(
        enquiry=enquiry,
        customer=None if enquiry is not None else customer,
        document=document,
        document_id=document_id,
        from_status=from_status or "",
        to_status=to_status,
        reason=reason or "",
        created_by_user_id=actor_user_id,
    )


def _move(
    record: Quotation | SalesOrder | Invoice,
    to_status: str,
    *,
    actor_user_id: uuid.UUID | None,
    reason: str = "",
) -> None:
    """Move a quote, a sales order or an invoice to `to_status`, if its table allows it."""
    document = _DOCUMENT_OF[type(record)]
    from_status = record.status
    if to_status not in _MOVES[document].get(from_status, set()):
        labels = dict(type(record)._meta.get_field("status").choices)
        raise InvalidStatusMoveError(
            document=SalesDocument(document).label.lower(),
            from_label=labels.get(from_status, from_status),
            to_label=labels.get(to_status, to_status),
        )
    record.status = to_status
    record.updated_by_user_id = actor_user_id
    record.save(update_fields=["status", "updated_by_user_id", "updated_at"])
    _record_change(
        enquiry=record.enquiry,
        customer=getattr(record, "customer", None),
        document=document,
        document_id=record.id,
        from_status=from_status,
        to_status=to_status,
        actor_user_id=actor_user_id,
        reason=reason,
    )


def enquiry_status_for(enquiry: Enquiry) -> str:
    """
    THE ENQUIRY'S STATUS, worked out from its documents (the owner, 2026-11-28):
    Closed if it has a confirmed sales order; Lost if it has quotes and every
    one is rejected; Quoted if any is a draft or sent; Open otherwise. Only
    each quote's LATEST version counts (2026-11-30): a revised one is history.
    Read WHOLE (step 2): every quote and order of the enquiry, seen or not.
    """
    if _has_won_order(enquiry):
        return EnquiryStatus.CLOSED
    with whole_deal():
        statuses = set(
            Quotation.objects.filter(enquiry=enquiry)
            .exclude(status=QuotationStatus.REVISED)
            .values_list("status", flat=True)
        )
    if not statuses:
        return EnquiryStatus.OPEN
    if statuses == {QuotationStatus.REJECTED}:
        return EnquiryStatus.LOST
    return EnquiryStatus.QUOTED


def sync_enquiry_status(
    enquiry: Enquiry | None, *, actor_user_id: uuid.UUID | None
) -> Enquiry | None:
    """
    Set the enquiry's status from its documents, recording the change if it
    moved. None (a quote with no enquiry) has no status to follow.
    """
    if enquiry is None:
        return None
    # A SYSTEM CONSEQUENCE: acting on a quote one may see (its own people,
    # piece 2-0) may move an enquiry one does not see -- so the status is
    # worked out over the WHOLE deal, every quote and order of it.
    with whole_deal():
        return _sync_enquiry_status(enquiry, actor_user_id=actor_user_id)


def _sync_enquiry_status(enquiry: Enquiry, *, actor_user_id: uuid.UUID | None) -> Enquiry:
    status = enquiry_status_for(enquiry)
    if status != enquiry.status:
        was = enquiry.status
        enquiry.status = status
        enquiry.updated_by_user_id = actor_user_id
        enquiry.save(update_fields=["status", "updated_by_user_id", "updated_at"])
        _record_change(
            enquiry=enquiry,
            document=SalesDocument.ENQUIRY,
            document_id=enquiry.id,
            from_status=was,
            to_status=status,
            actor_user_id=actor_user_id,
        )
    return enquiry


def _locked_enquiry(enquiry_id: uuid.UUID) -> Enquiry:
    """
    The enquiry, LOCKED for the rest of the transaction. Every quote and order
    action takes this lock first, so two people acting on one deal queue up:
    "one live order per enquiry" is checked and kept under it.
    """
    enquiry = Enquiry.objects.select_for_update().filter(id=enquiry_id).first()
    if not enquiry:
        raise not_found("Enquiry")
    return enquiry


def _locked_quote(
    enquiry_id: uuid.UUID | None, quote_id: uuid.UUID
) -> tuple[Quotation, Enquiry | None]:
    """
    The quote an action is about, and its enquiry. Made from an enquiry: the
    ENQUIRY is locked (as every quote and order action on a deal does) and the
    quote must be one of its own. With no enquiry (2026-12-02): the QUOTE itself
    is locked, and it must really have none -- a quote of an enquiry is always
    acted on through its enquiry.
    """
    # THE QUOTE MUST BE THE CALLER'S TO SEE (piece 2-0, 2026-12-09): its own
    # owner or creator, or somebody above either -- or whoever sees its enquiry.
    # Its enquiry is then locked WHOEVER may see it: the lock keeps the deal
    # whole, it is not a second visibility test.
    if not Quotation.objects.filter(visible_quotes_q()).filter(
        id=quote_id, enquiry_id=enquiry_id
    ).exists():
        raise not_found("Quotation")
    if enquiry_id is not None:
        enquiry = _locked_deal_enquiry(enquiry_id)
        quote = Quotation.objects.filter(id=quote_id, enquiry=enquiry).first()
    else:
        enquiry = None
        quote = (
            Quotation.objects.select_for_update()
            .filter(id=quote_id, enquiry__isnull=True)
            .first()
        )
    if not quote:
        raise not_found("Quotation")
    return quote, enquiry


def _locked_deal_enquiry(enquiry_id: uuid.UUID) -> Enquiry:
    """
    The enquiry of a quote or order the caller may act on, LOCKED -- read past
    both walls, because the quote or order has already passed them and a deal
    lives at one territory (`home_follows`: a quote and an order take their
    enquiry's every time they are saved). A quote's owner may work it without seeing the
    enquiry it came from (piece 2-0); the lock still queues everybody acting
    on that deal.
    """
    enquiry = Enquiry.all_territories.select_for_update().filter(
        id=enquiry_id
    ).first()
    if not enquiry:
        raise not_found("Enquiry")
    return enquiry


def _lock_order_deal(order: SalesOrder) -> Enquiry | None:
    """
    Take the lock every order action takes first: its ENQUIRY's -- or, for an
    order with no enquiry (2026-12-02), its QUOTE's. Returns the enquiry, if any.
    """
    if order.enquiry_id is not None:
        # `_get_order()` has checked the order is the caller's to see.
        return _locked_deal_enquiry(order.enquiry_id)
    if order.quotation_id is not None:
        Quotation.objects.select_for_update().filter(id=order.quotation_id).first()
    else:
        # A DIRECT order (2026-12-02) has no deal around it: it locks itself.
        SalesOrder.objects.select_for_update().filter(id=order.id).first()
    return None


def _order_named(order: SalesOrder) -> str:
    """'sales order OC/...' -- or just 'a sales order' when the caller may not see it (step 2)."""
    if SalesOrder.objects.filter(pk=order.pk).filter(visible_orders_q()).exists():
        return f"sales order {order.order_no}"
    return "a sales order"


def _live_order(*, enquiry: Enquiry | None = None, quote: Quotation | None = None):
    """
    The draft or confirmed sales order of this enquiry (or quote), if any --
    WHOLE (step 2): "one live order per enquiry" counts an order the caller
    cannot see, or a Delhi rep allowed to convert North's quote would make a
    second one behind North's back.
    """
    with whole_deal():
        orders = SalesOrder.objects.filter(status__in=LIVE_ORDER_STATUSES)
        if enquiry is not None:
            orders = orders.filter(enquiry=enquiry)
        if quote is not None:
            orders = orders.filter(quotation=quote)
        return orders.first()


# ---------------------------------------------------------------------------
# Quote moves
# ---------------------------------------------------------------------------


@tenant_atomic
def reject_quotation(
    *, enquiry_id: uuid.UUID | None, quote_id: uuid.UUID, actor_user_id: uuid.UUID, reason: str = ""
) -> Enquiry | None:
    """The customer turned a sent quote down. The enquiry is Lost once all are."""
    quote, enquiry = _locked_quote(enquiry_id, quote_id)
    if _live_order(quote=quote) is not None:
        raise ConflictError(
            code="quote_has_order",
            message="This quote has a sales order. Delete the draft order or void it first.",
        )
    _move(quote, QuotationStatus.REJECTED, actor_user_id=actor_user_id, reason=reason)
    return sync_enquiry_status(enquiry, actor_user_id=actor_user_id)


@tenant_atomic
def reopen_quotation(
    *, enquiry_id: uuid.UUID | None, quote_id: uuid.UUID, actor_user_id: uuid.UUID
) -> Enquiry | None:
    """Mark a rejected quote as sent again -- only while its enquiry is not closed."""
    quote, enquiry = _locked_quote(enquiry_id, quote_id)
    _assert_enquiry_not_closed(enquiry)
    if quote.status != QuotationStatus.REJECTED:
        raise ConflictError(code="not_rejected", message="Only a rejected quote can be reopened.")
    _move(quote, QuotationStatus.SENT, actor_user_id=actor_user_id)
    return sync_enquiry_status(enquiry, actor_user_id=actor_user_id)


#: Copied from a quote into its revision: everything it says, nothing about
#: where it stands (status, number, who made it, its own revision fields).
_NOT_COPIED_ON_REVISE = {
    "id",
    "quote_no",
    "status",
    "revised_from",
    "revision_no",
    "revision_reason",
    "created_at",
    "updated_at",
    "created_by_user_id",
    "updated_by_user_id",
    "commission_payment_ref",
    "commission_paid_at",
    # Its own dates come when IT is sent (the term is copied).
    "sent_on",
    "valid_until",
}


def _base_quote_no(quote: Quotation) -> str:
    """The original's number: QT/DLM/26-27/0005 for 0005, 0005-R1, 0005-R2."""
    if quote.revision_no == 0:
        return quote.quote_no
    return quote.quote_no.rsplit("-R", 1)[0]


@tenant_atomic
def revise_quotation(
    *, enquiry_id: uuid.UUID | None, quote_id: uuid.UUID, actor_user_id: uuid.UUID, reason: str
) -> Quotation:
    """
    REVISE A QUOTE (the owner, 2026-11-30): a sent or rejected quote is copied
    into a new DRAFT on the same enquiry -- its lines, terms, addresses,
    commission -- numbered as the original plus "-R1", "-R2", and the quote it
    replaced becomes REVISED, kept exactly as the customer received it. The
    reason is required and kept on the revision and in the history.

    Refused: a draft (edit it instead), a confirmed quote (void its order
    first), a revised one (revise the latest), on a closed enquiry, while the
    quote has a draft sales order, or once commission has been paid on it.
    """
    quote, enquiry = _locked_quote(enquiry_id, quote_id)
    reason = (reason or "").strip()
    if not reason:
        raise InvalidInputError(message="Say why the quote is being revised.")
    refusals = {
        QuotationStatus.DRAFT: "A draft is not sent yet: edit it instead of revising it.",
        QuotationStatus.CONFIRMED: "A confirmed quote has its sales order. Void the order first.",
        QuotationStatus.REVISED: "This version has already been revised. Revise the latest one.",
    }
    if quote.status in refusals:
        raise ConflictError(code="quote_not_revisable", message=refusals[quote.status])
    _assert_enquiry_not_closed(enquiry)
    if _live_order(quote=quote) is not None:
        raise ConflictError(
            code="quote_has_order",
            message="This quote has a draft sales order. Delete the draft first.",
        )
    with whole_deal():
        has_payouts = quote.payouts.exists()
    if has_payouts:
        raise ConflictError(
            code="quote_has_payouts",
            message="Commission has been paid on this quote, so it cannot be revised.",
        )

    revision_no = quote.revision_no + 1
    copied = {
        field.attname: getattr(quote, field.attname)
        for field in Quotation._meta.concrete_fields
        if field.name not in _NOT_COPIED_ON_REVISE
    }
    revision = Quotation(
        **copied,
        quote_no=f"{_base_quote_no(quote)}-R{revision_no}",
        status=QuotationStatus.DRAFT,
        revised_from=quote,
        revision_no=revision_no,
        revision_reason=reason,
        created_by_user_id=actor_user_id,
    )
    revision.save()
    for item in quote.items.all():
        # The same line on the revision: a new row, the prices as they were.
        item.pk = uuid.uuid4()
        item._state.adding = True
        item.quotation = revision
        item.created_by_user_id = actor_user_id
        item.updated_by_user_id = None
        item.save()

    _move(quote, QuotationStatus.REVISED, actor_user_id=actor_user_id, reason=reason)
    _record_change(
        enquiry=enquiry,
        customer=quote.customer,
        document=SalesDocument.QUOTATION,
        document_id=revision.id,
        from_status="",
        to_status=QuotationStatus.DRAFT,
        actor_user_id=actor_user_id,
        reason=f"Revision of {quote.quote_no}: {reason}",
    )
    sync_enquiry_status(enquiry, actor_user_id=actor_user_id)
    return revision


def _assert_enquiry_not_closed(enquiry: Enquiry | None) -> None:
    if enquiry is not None and enquiry.status == EnquiryStatus.CLOSED:
        raise ConflictError(
            code="enquiry_closed",
            message="This enquiry is closed: its sales order is confirmed. "
            "Raise a new enquiry for a new sale or an AMC renewal.",
        )


# ---------------------------------------------------------------------------
# Sales orders
# ---------------------------------------------------------------------------

#: What Edit (a draft order) may change. Lines are replaced as a whole.
ORDER_EDITABLE = (
    "order_date",
    "expected_date",
    "customer_name",
    "contact_person",
    "phone",
    "email",
    "gst",
    "billing_address",
    "shipping_address",
    "shipping_pincode",
    "service_interval",
    "payment_terms",
    "amc_start",
    "amc_end",
    "terms",
    "notes",
    # A DIRECT order's reference (2026-12-02); ignored on an order from a quote.
    "reference_no",
    # The quote-style From / To blocks (2026-12-02).
    "from_company_name",
    "from_address",
    "from_phone",
    "from_email",
    "from_state",
    "from_gst",
    "from_pan",
    "pan",
    "place_of_supply",
)


def _generate_order_number(territory_id: uuid.UUID) -> str:
    """
    OC/DLM/26-27/0001 -- a sales order's number. One series with the numbers
    the sites already carry from before sales orders existed, so none repeats.
    """
    return _next_number(
        SalesOrder, "order_no", "OC", territory_id, also=((ConfirmedSite, "oc_number"),)
    )


def _get_order(order_id: uuid.UUID) -> SalesOrder:
    """
    A sales order the caller may see (`visible_orders_q()`: its own people, its
    enquiry's or its quote's). `SalesOrder.objects` is the territory wall only.
    """
    orders = SalesOrder.objects.filter(id=order_id).filter(visible_orders_q())
    order = orders.select_related("enquiry", "customer", "quotation").first()
    if not order:
        raise not_found("Sales order")
    return order


def _write_order_items(order: SalesOrder, items: list[dict], actor_user_id: uuid.UUID) -> None:
    previous = {i.product_id: i.locked_base_price for i in order.items.all() if i.product_id}
    # R3: an item new to this order fits the territory the order is filed at.
    assert_lines_fit(
        [item.get("product_id") for item in items], order.territory_id, kept=previous.keys()
    )
    order.items.all().delete()
    for index, item in enumerate(items):
        SalesOrderItem.objects.create(
            sales_order=order,
            product_id=item.get("product_id"),
            item_name=_line_item_name(item, index),
            description=item.get("description", ""),
            hsn_code=item.get("hsn", ""),
            unit=_line_unit(item),
            locked_base_price=_locked_base_price(item, previous),
            locked_margin=item.get("margin", 0),
            locked_gst_rate=item.get("gst_rate", 18),
            quantity=item.get("quantity", 1),
            created_by_user_id=actor_user_id,
        )


@tenant_atomic
def create_sales_order(
    *,
    enquiry_id: uuid.UUID | None,
    quote_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    confirm: bool = False,
) -> SalesOrder:
    """
    CONVERT TO SALES ORDER: a DRAFT order from a sent quote, copying its
    customer, lines and terms. The quote stays Sent until the order is
    confirmed (recommendation C), and the enquiry stays Quoted.

    A QUOTE WITH NO ENQUIRY (`enquiry_id` None, the owner, 2026-12-02, step B)
    makes an order with none either: for the quote's customer, living where
    they live; one live order per quote instead of per enquiry.
    """
    quote, enquiry = _locked_quote(enquiry_id, quote_id)
    _assert_enquiry_not_closed(enquiry)
    if quote.status != QuotationStatus.SENT:
        raise ConflictError(
            code="quote_not_sent",
            message="Only a sent quote can be converted to a sales order. Send it first.",
        )
    # AN EXPIRED QUOTE IS NOT CONVERTED (the owner, 2026-11-30): its prices no
    # longer hold. Revise it -- the revision is sent with a fresh validity. (A
    # draft order made while it was valid may still be confirmed.)
    if quote.is_expired:
        raise ConflictError(
            code="quote_expired",
            message=f"Quote {quote.quote_no} expired on {quote.valid_until:%d %b %Y}. "
            "Revise it to send fresh terms.",
        )
    existing = _live_order(enquiry=enquiry) if enquiry is not None else _live_order(quote=quote)
    if existing is not None:
        raise ConflictError(
            code="enquiry_has_order",
            message=f"This {'enquiry' if enquiry is not None else 'quote'} already has "
            f"{_order_named(existing)}. Delete that draft or void that order first.",
        )

    customer = enquiry.customer if enquiry is not None else quote.customer
    # Who to reach: the enquiry's (or quote's) contact, else the customer's primary.
    if enquiry is not None:
        contact = enquiry.the_contact
    else:
        contact = quote.contact or customer.primary_contact
    order = SalesOrder.objects.create(
        enquiry=enquiry,
        customer=customer,
        quotation=quote,
        order_no=_generate_order_number(
            enquiry.territory_id if enquiry is not None else customer.territory_id
        ),
        order_type=quote.quote_type,
        customer_name=enquiry.party_name if enquiry is not None else customer.name,
        contact_person=quote.to_contact_person or (contact.name if contact else ""),
        phone=quote.to_phone or (contact.phone if contact else ""),
        email=quote.to_email
        or (contact.email if contact else "")
        or (customer.email if customer else ""),
        gst=quote.to_gst or customer.gstin,
        pan=quote.to_pan or customer.pan,
        place_of_supply=quote.to_state or customer.place_of_supply,
        # Who sells: the quote's "From", as the customer received it (2026-12-02).
        from_company_name=quote.from_company_name,
        from_address=quote.from_address,
        from_phone=quote.from_phone,
        from_email=quote.from_email,
        from_state=quote.from_state,
        from_gst=quote.from_gst,
        from_pan=quote.from_pan,
        # The customer's payment terms, COPIED (2026-12-01): the order keeps its own.
        payment_terms=customer.payment_terms,
        # The company's two addresses (2026-11-30); the quote's typed one wins for billing.
        billing_address=quote.to_address or (customer.address("billing") if customer else ""),
        shipping_address=(
            (customer.address("shipping") or customer.address("billing")) if customer else ""
        ),
        shipping_pincode=(
            (customer.shipping_zip_code or customer.billing_zip_code)[:10] if customer else ""
        ),
        # The quote's type, as the customer was quoted it.
        amc_type=quote.amc_type if quote.quote_type == QuoteType.AMC else "",
        amc_type_id=quote.amc_type_id if quote.quote_type == QuoteType.AMC else None,
        service_interval=quote.service_interval if quote.quote_type == QuoteType.AMC else "",
        terms=quote.terms,
        created_by_user_id=actor_user_id,
    )
    for line in quote.items.all():
        SalesOrderItem.objects.create(
            sales_order=order,
            product_id=line.product_id,
            item_name=line.item_name,
            description=line.description,
            hsn_code=line.hsn_code,
            unit=line.unit,
            locked_base_price=line.locked_base_price,
            locked_margin=line.locked_margin,
            locked_gst_rate=line.locked_gst_rate,
            quantity=line.quantity,
            created_by_user_id=actor_user_id,
        )
    _record_change(
        enquiry=enquiry,
        customer=customer,
        document=SalesDocument.SALES_ORDER,
        document_id=order.id,
        from_status="",
        to_status=SalesOrderStatus.DRAFT,
        actor_user_id=actor_user_id,
    )
    return _confirm_on_create(order, confirm=confirm, actor_user_id=actor_user_id)


def _confirm_on_create(order: SalesOrder, *, confirm: bool, actor_user_id) -> SalesOrder:
    """
    NO DRAFT STEP (the owner, 2026-12-15): an order is confirmed as it is made,
    by somebody who may confirm (`confirm`). Not an AMC: confirming one chooses
    the site it covers, so an AMC still waits for its Confirm. A person who may
    only create (a sales representative) leaves a draft for a manager.
    """
    if confirm and order.order_type != QuoteType.AMC:
        return confirm_sales_order(order_id=order.id, actor_user_id=actor_user_id)
    return order


#: What a direct order takes from its customer when the form leaves it empty.
_DIRECT_FROM_CUSTOMER = (
    "pan",
    "place_of_supply",
    "customer_name",
    "contact_person",
    "phone",
    "email",
    "gst",
    "billing_address",
    "shipping_address",
    "shipping_pincode",
    "payment_terms",
)


@tenant_atomic
def create_direct_sales_order(
    *,
    customer_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    order_type: str = QuoteType.STANDARD,
    contact_id: uuid.UUID | None = None,
    items: list[dict] | None = None,
    confirm: bool = False,
    **fields,
) -> SalesOrder:
    """
    A DIRECT SALES ORDER (the owner, 2026-12-02): made on Sales Orders with no
    quote and no enquiry, for a customer the person may see (and maybe one of
    their contact persons), with a reference typed freely. A DRAFT, like a
    converted order; the form's details win, and what it leaves empty is taken
    from the customer (name, contact, addresses, GSTIN, payment terms). It lives
    -- and is numbered -- where its customer lives.
    """
    owner = fields.pop(OWNER_FIELD, None)
    customer = _get_customer(customer_id)
    if customer is None:
        raise InvalidInputError(message="Choose the customer this sales order is for.")
    contact = _get_contact(contact_id)
    if contact is not None and contact.customer_id != customer.id:
        raise InvalidInputError(message="That contact person is not one of this customer's.")
    if order_type not in QuoteType.values:
        raise InvalidInputError(message="Unknown sales order type.", order_type=order_type)
    if not items:
        raise InvalidInputError(message="A sales order needs at least one line.")
    contact = contact or customer.primary_contact
    taken = {
        "customer_name": customer.name,
        "contact_person": contact.name if contact else "",
        "phone": (contact.phone if contact else "") or customer.work_phone or customer.mobile,
        "email": (contact.email if contact else "") or customer.email,
        "gst": customer.gstin,
        "billing_address": customer.address("billing"),
        "shipping_address": customer.address("shipping") or customer.address("billing"),
        "shipping_pincode": (customer.shipping_zip_code or customer.billing_zip_code)[:10],
        "payment_terms": customer.payment_terms,
        "pan": customer.pan,
        "place_of_supply": customer.place_of_supply or customer.billing_state,
    }
    # Who sells: the territory the order will live at (its customer's).
    taken.update(
        {f"from_{key}": value for key, value in seller_details(customer.territory_id).items()}
    )
    values = {key: value for key, value in fields.items() if key in ORDER_EDITABLE}
    for key in (*_DIRECT_FROM_CUSTOMER, *(k for k in taken if k.startswith("from_"))):
        if not values.get(key):
            values[key] = taken[key]
    for key, value in list(values.items()):
        if value is None:
            values[key] = _ORDER_FIELD_EMPTY.get(key)
    if order_type == QuoteType.AMC:
        values.update(_amc_type_fields(fields.get("amc_type_id"), customer.territory_id))
    else:
        values.update(service_interval="", amc_start=None, amc_end=None)
    if values.get("order_date") is None:
        values.pop("order_date", None)  # the model's default: today
    order = SalesOrder.objects.create(
        customer=customer,
        order_no=_generate_order_number(customer.territory_id),
        order_type=order_type,
        created_by_user_id=actor_user_id,
        owner_user_id=owner or actor_user_id,
        **values,
    )
    _write_order_items(order, items, actor_user_id)
    _record_change(
        enquiry=None,
        customer=customer,
        document=SalesDocument.SALES_ORDER,
        document_id=order.id,
        from_status="",
        to_status=SalesOrderStatus.DRAFT,
        actor_user_id=actor_user_id,
    )
    return _confirm_on_create(order, confirm=confirm, actor_user_id=actor_user_id)


#: An order that may still be edited: until it is invoiced (the owner, 2026-12-15).
EDITABLE_ORDER_STATUSES = (SalesOrderStatus.DRAFT, SalesOrderStatus.CONFIRMED)


@tenant_atomic
def update_sales_order(
    *, order_id: uuid.UUID, actor_user_id: uuid.UUID, items: list[dict] | None = None, **fields
) -> SalesOrder:
    """
    Edit an order, draft or CONFIRMED (the owner, 2026-12-15: with no draft step
    a confirmed order must still be correctable) -- until it is invoiced; then
    the invoice is the record, and a mistake means voiding it. A confirmed AMC's
    new period may not overlap another AMC on its site.
    """
    order = _get_order(order_id)
    _lock_order_deal(order)
    order.refresh_from_db()
    if order.status not in EDITABLE_ORDER_STATUSES:
        raise ConflictError(
            code="order_not_editable",
            message=f"{order.order_no} is {SalesOrderStatus(order.status).label.lower()}: "
            "it can no longer be edited. Void its invoice first.",
        )
    if order.quotation_id is not None:
        fields.pop("reference_no", None)
    set_owner(order, fields.pop(OWNER_FIELD, None))
    for key, value in fields.items():
        if key in ORDER_EDITABLE:
            setattr(order, key, value if value is not None else _ORDER_FIELD_EMPTY.get(key))
    if order.order_type == QuoteType.AMC:
        if "amc_type_id" in fields:
            chosen = _amc_type_fields(fields["amc_type_id"], order.territory_id, current=order)
            order.amc_type, order.amc_type_id = chosen["amc_type"], chosen["amc_type_id"]
    else:
        order.amc_type, order.amc_type_id, order.service_interval = "", None, ""
        order.amc_start = order.amc_end = None
    if order.order_type == QuoteType.AMC and order.status == SalesOrderStatus.CONFIRMED:
        if not order.amc_start or not order.amc_end:
            raise InvalidInputError(message="An AMC order needs its contract start and end dates.")
        if order.amc_end < order.amc_start:
            raise InvalidInputError(message="The AMC cannot end before it starts.")
        if order.site_id:
            clash = _overlapping_amc(
                site=order.site, start=order.amc_start, end=order.amc_end, except_id=order.id
            )
            if clash is not None:
                raise ConflictError(
                    code="amc_overlap",
                    message=f"This site already has AMC {clash.order_no} from {clash.amc_start} "
                    f"to {clash.amc_end}. A renewal starts after it ends.",
                )
    order.updated_by_user_id = actor_user_id
    order.save()
    if items is not None:
        if not items:
            raise InvalidInputError(message="A sales order needs at least one line.")
        _write_order_items(order, items, actor_user_id)
    return order


#: What an emptied field is stored as (dates are NULL, text is blank).
_ORDER_FIELD_EMPTY = {"order_date": None, "expected_date": None, "amc_start": None, "amc_end": None}


@tenant_atomic
def delete_sales_order(*, order_id: uuid.UUID, actor_user_id: uuid.UUID) -> Enquiry | None:
    """Delete a DRAFT order. Its quote and enquiry never moved, so nothing else changes."""
    order = _get_order(order_id)
    enquiry = _lock_order_deal(order)
    order.refresh_from_db()
    if order.status != SalesOrderStatus.DRAFT:
        raise ConflictError(
            code="order_not_draft",
            message="Only a draft sales order can be deleted. Void a confirmed one instead.",
        )
    _record_change(
        enquiry=enquiry,
        customer=order.customer,
        document=SalesDocument.SALES_ORDER,
        document_id=order.id,
        from_status=SalesOrderStatus.DRAFT,
        to_status="DELETED",
        actor_user_id=actor_user_id,
    )
    order.delete()
    return enquiry


def _overlapping_amc(*, site: ConfirmedSite, start, end, except_id=None) -> SalesOrder | None:
    """A confirmed AMC on this site whose period meets [start, end]."""
    clash = SalesOrder.all_territories.filter(
        site=site,
        order_type=QuoteType.AMC,
        status__in=WON_ORDER_STATUSES,
        amc_start__lte=end,
        amc_end__gte=start,
    )
    if except_id:
        clash = clash.exclude(id=except_id)
    return clash.first()


def _site_for_confirm(
    order: SalesOrder, *, site_id: uuid.UUID | None, actor_user_id: uuid.UUID
) -> ConfirmedSite | None:
    """
    THE SITE A CONFIRMED ORDER IS FOR (recommendation E). A STANDARD order makes
    (or, after a void, reopens) its enquiry's site. An AMC covers `site_id` --
    one of the customer's active sites -- or, with none named, makes a site for
    its own enquiry from the order's shipping address (a machine sold elsewhere).
    """
    enquiry = order.enquiry
    if order.order_type == QuoteType.AMC and site_id:
        site = (
            ConfirmedSite.objects.select_for_update()
            .filter(party_sites(order), id=site_id, is_active=True)
            .first()
        )
        if not site:
            raise InvalidInputError(
                message="Choose one of this customer's sites for the AMC.", site_id=str(site_id)
            )
        return site
    if site_id:
        raise InvalidInputError(message="A standard order makes its own site; none is chosen.")
    if enquiry is None:
        # NO ENQUIRY (2026-12-02): a site belongs to an enquiry, so a standard
        # order makes none, and an AMC must cover one the customer already has.
        if order.order_type == QuoteType.AMC:
            raise InvalidInputError(
                message="An AMC with no enquiry covers one of the customer's sites: choose it."
            )
        return None

    site = ConfirmedSite.all_territories.select_for_update().filter(enquiry=enquiry).first()
    if site is None:
        return ConfirmedSite.objects.create(
            enquiry=enquiry,
            oc_number=order.order_no,
            address=order.shipping_address,
            pincode=order.shipping_pincode,
            installation_date=order.expected_date,
            created_by_user_id=actor_user_id,
        )
    site.is_active = True
    site.oc_number = order.order_no
    if not site.address:
        site.address = order.shipping_address
    if not site.pincode:
        site.pincode = order.shipping_pincode
    site.save(update_fields=["is_active", "oc_number", "address", "pincode", "updated_at"])
    return site


@tenant_atomic
def confirm_sales_order(
    *, order_id: uuid.UUID, actor_user_id: uuid.UUID, site_id: uuid.UUID | None = None
) -> SalesOrder:
    """
    CONFIRM: the order Confirmed, its quote Confirmed and its enquiry Closed, in
    one transaction. An AMC needs its contract period, which may not overlap
    another confirmed AMC on the same site (renewals follow on, never overlap).
    """
    order = _get_order(order_id)
    enquiry = _lock_order_deal(order)
    order.refresh_from_db()
    # None on a DIRECT order (2026-12-02): nothing else moves with it.
    # The order's OWN quote, by the order's key: read whole (step 2).
    quote = _order_quote(order)
    if order.status != SalesOrderStatus.DRAFT:
        raise InvalidStatusMoveError(
            document="sales order",
            from_label=SalesOrderStatus(order.status).label,
            to_label=SalesOrderStatus.CONFIRMED.label,
        )
    if quote is not None and quote.status != QuotationStatus.SENT:
        raise ConflictError(
            code="quote_not_sent",
            message=f"Quote {quote.quote_no} is no longer sent, so this order cannot be confirmed.",
        )
    if not order.items.exists():
        raise InvalidInputError(message="A sales order needs at least one line.")
    if order.order_type == QuoteType.AMC:
        if not order.amc_start or not order.amc_end:
            raise InvalidInputError(message="An AMC order needs its contract start and end dates.")
        if order.amc_end < order.amc_start:
            raise InvalidInputError(message="The AMC cannot end before it starts.")

    site = _site_for_confirm(order, site_id=site_id, actor_user_id=actor_user_id)
    if order.order_type == QuoteType.AMC and site is not None:
        clash = _overlapping_amc(site=site, start=order.amc_start, end=order.amc_end)
        if clash is not None:
            raise ConflictError(
                code="amc_overlap",
                message=f"This site already has AMC {clash.order_no} from {clash.amc_start} to "
                f"{clash.amc_end}. A renewal starts after it ends.",
            )

    order.site = site
    order.confirmed_at = timezone.now()
    order.save(update_fields=["site", "confirmed_at", "updated_at"])
    _move(order, SalesOrderStatus.CONFIRMED, actor_user_id=actor_user_id)
    if quote is None:
        return order
    _move(quote, QuotationStatus.CONFIRMED, actor_user_id=actor_user_id)
    # The agent's commission is NOT payable yet: it becomes payable once the
    # order is INVOICED (the owner, 2026-11-30, answering Q102) -- `issue_invoice`.
    sync_enquiry_status(enquiry, actor_user_id=actor_user_id)
    return order




def _order_quote(order: SalesOrder) -> Quotation | None:
    """An order's OWN quote, by the order's key -- read whole (step 2). None for a direct order."""
    if not order.quotation_id:
        return None
    return Quotation.all_territories.filter(id=order.quotation_id).first()


def _void_blockers(order: SalesOrder, quote: Quotation | None) -> list[str]:
    """What stops a confirmed order being voided: records that happened under it -- WHOLE."""
    with whole_deal():
        return _count_void_blockers(order, quote)


def _count_void_blockers(order: SalesOrder, quote: Quotation | None) -> list[str]:
    reasons = []
    if quote is None:
        # A DIRECT order (2026-12-02): no commission, no AMC visits, no site of its own.
        return reasons
    if quote.commission_status == "PAID" or quote.total_commission_paid > 0:
        reasons.append("commission already paid out")
    if order.order_type == QuoteType.AMC:
        return reasons
    # A standard order's site: a confirmed AMC on it. (The old Site Services'
    # reports and complaints at a site went on 2026-12-16.)
    site = order.site
    if site is not None and site.enquiry_id == order.enquiry_id:
        if site.sales_orders.filter(
            order_type=QuoteType.AMC, status__in=WON_ORDER_STATUSES
        ).exists():
            reasons.append("a confirmed AMC on its site")
    return reasons


@tenant_atomic
def void_sales_order(
    *,
    order_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    reason: str = "",
    confirmed: bool = False,
) -> SalesOrder:
    """
    VOID a confirmed order (recommendation D): it stays on record as Void, its
    quote goes back to Sent and its enquiry back to Quoted. Refused while
    anything happened under it. A standard order's site is closed again.
    (`confirmed` is kept for the API; it confirmed cancelling the old Site
    Services' AMC visits, which went on 2026-12-16.)
    """
    order = _get_order(order_id)
    enquiry = _lock_order_deal(order)
    order.refresh_from_db()
    # The order's OWN quote, by the order's key: read whole (step 2).
    quote = _order_quote(order)
    invoice = _live_invoice(order)
    if invoice is not None:
        # INVOICED ORDERS ARE NOT VOIDED (Q100): the invoice is a legal document.
        raise ConflictError(
            code="order_has_invoice",
            message=f"This order has invoice {invoice.invoice_no}. Void the invoice first.",
        )
    if order.status != SalesOrderStatus.CONFIRMED:
        raise InvalidStatusMoveError(
            document="sales order",
            from_label=SalesOrderStatus(order.status).label,
            to_label=SalesOrderStatus.VOID.label,
        )
    blockers = _void_blockers(order, quote)
    if blockers:
        raise ConflictError(
            code="order_has_records",
            message="This order cannot be voided: " + ", ".join(blockers) + ".",
        )
    own_site = order.site is not None and order.site.enquiry_id == order.enquiry_id
    if order.order_type != QuoteType.AMC and own_site:
        ConfirmedSite.all_territories.filter(id=order.site_id).update(is_active=False)

    order.voided_at = timezone.now()
    order.void_reason = reason or ""
    order.save(update_fields=["voided_at", "void_reason", "updated_at"])
    _move(order, SalesOrderStatus.VOID, actor_user_id=actor_user_id, reason=reason)
    if quote is None:
        return order
    _move(quote, QuotationStatus.SENT, actor_user_id=actor_user_id, reason="Sales order voided")
    if quote.commission_status == "PAYABLE":
        quote.commission_status = "PENDING"
        quote.save(update_fields=["commission_status"])
    sync_enquiry_status(enquiry, actor_user_id=actor_user_id)
    return order


# ============================================================================
# Invoices (the owner, 2026-11-30)
#
# NO DRAFT. Two ways in, one review: from a CONFIRMED sales order (its lines,
# read-only; one invoice per order) or STANDALONE (a company / contact and lines
# picked by hand). `prepare_invoice()` builds the whole invoice WITHOUT SAVING
# it -- the review page shows exactly that -- and `create_invoice()` builds the
# same, checks it, and saves it numbered IN/DLM/2627/0001 in one transaction.
# Void keeps the number (never reused) and sends an order back to Confirmed.
# ============================================================================

_PAISE = Decimal("0.01")
_RUPEE = Decimal("1")


def _paise(value) -> Decimal:
    return Decimal(value).quantize(_PAISE, rounding=ROUND_HALF_UP)


def _invoice_fy(day: datetime.date) -> str:
    """2627 for any date from 1 Apr 2026 to 31 Mar 2027 -- the 4-character year."""
    return _financial_year_label(day).replace("-", "")


def _generate_invoice_number(territory_id: uuid.UUID, invoice_date: datetime.date) -> str:
    """
    IN/DLM/2627/0001 (the owner, 2026-11-30): EXACTLY 16 CHARACTERS, GST Rule
    46's limit -- "IN", the territory's 3-character code, the financial year of
    the invoice date and a 4-digit count per territory per year. Consecutive and
    never reused: a number is taken only by a saved invoice, never deleted.
    """
    from core.organizations.models import Territory

    territory = Territory.objects.using("default").get(pk=territory_id)
    code = territory.code or ""
    if not is_valid_territory_code(code):
        raise InvoiceCodeNotThreeError(territory.display_name, code)
    head = f"IN/{code}/{_invoice_fy(invoice_date)}/"
    number = _next_in_series(Invoice, "invoice_no", head, territory_id)
    if len(number) > 16:
        raise ConflictError(
            code="invoice_series_full",
            message=f"{territory.display_name} has used all 9999 invoice numbers this year.",
        )
    return number


def _seller_of(territory_id: uuid.UUID, quote: Quotation | None) -> dict:
    """
    WHO SELLS: the territory the invoice is filed at, as it is now. Its GSTIN's
    first two digits are its state code; with no GSTIN, its state's. The street
    is not kept on a territory, so an order's quote's typed address is used when
    it has one, else the territory's city, state and PIN.
    """
    from core.organizations.models import Territory

    territory = Territory.objects.using("default").select_related("organization").get(
        pk=territory_id
    )
    place = ", ".join(p for p in (territory.city, territory.state, territory.postal_code) if p)
    state_code = territory.gstin[:2] if territory.gstin else gst_state_code(territory.state)
    return {
        "territory": territory,
        "seller_name": territory.display_name,
        "seller_gstin": territory.gstin or "",
        "seller_pan": territory.pan or "",
        "seller_address": (quote.from_address if quote and quote.from_address else place),
        "seller_state": GST_STATES.get(state_code, territory.state or ""),
        "seller_state_code": state_code,
        "seller_phone": territory.phone or "",
        "seller_email": territory.email or "",
    }


def _place_of_supply_for(company: Customer | None, buyer_gstin: str) -> str:
    """
    THE DEFAULT PLACE OF SUPPLY: where the goods go (the company's shipping
    state), else its billing state, else the state its GSTIN is registered in.
    Only a state on the GST list counts; the review page can change it.
    """
    if company is not None:
        for state in (company.shipping_state, company.billing_state):
            if gst_state_code(state):
                return GST_STATES[gst_state_code(state)]
    if buyer_gstin and buyer_gstin[:2] in GST_STATES:
        return GST_STATES[buyer_gstin[:2]]
    return ""


def _work_out_totals(invoice: Invoice, lines: list[InvoiceItem]) -> None:
    """
    THE TAX, line by line, rounded to paise (2026-11-30): CGST and SGST at half
    the rate each when the seller's state is the place of supply, IGST at the
    full rate otherwise. The grand total is rounded to the rupee and the
    difference shown as Round off, as Indian invoices print it. Nothing saved.
    """
    intra = bool(invoice.seller_state_code) and (
        invoice.seller_state_code == invoice.place_of_supply_code
        or not invoice.place_of_supply_code
    )
    invoice.tax_mode = TaxMode.INTRA if intra else TaxMode.INTER
    subtotal = cgst = sgst = igst = Decimal("0")
    for line in lines:
        taxable = _paise(Decimal(line.quantity) * line.rate)
        tax = taxable * line.gst_rate / Decimal("100")
        if intra:
            line.cgst_amount = line.sgst_amount = _paise(tax / 2)
            line.igst_amount = Decimal("0")
        else:
            line.cgst_amount = line.sgst_amount = Decimal("0")
            line.igst_amount = _paise(tax)
        line.taxable_amount = taxable
        line.total_amount = taxable + line.cgst_amount + line.sgst_amount + line.igst_amount
        subtotal += taxable
        cgst += line.cgst_amount
        sgst += line.sgst_amount
        igst += line.igst_amount
    before = subtotal + cgst + sgst + igst
    total = before.quantize(_RUPEE, rounding=ROUND_HALF_UP)
    invoice.subtotal, invoice.cgst, invoice.sgst, invoice.igst = subtotal, cgst, sgst, igst
    invoice.round_off = total - before
    invoice.total = total


def _live_invoice(order: SalesOrder) -> Invoice | None:
    """The order's issued invoice, if any (one per order)."""
    return Invoice.all_territories.filter(
        sales_order=order, status__in=LIVE_INVOICE_STATUSES
    ).first()


def _field_error(field: str, code: str, detail: str, message: str = "") -> InvalidInputError:
    return InvalidInputError(
        message=message or detail,
        field_errors=[FieldError(field=field, code=code, detail=detail)],
    )


def _checked_gstin(value: str | None, field: str) -> str:
    gstin = (value or "").strip().upper()
    if gstin and not is_valid_gstin(gstin):
        raise _field_error(
            field,
            "invalid_gstin",
            "That is not a valid GSTIN. Check it against the registration certificate.",
        )
    return gstin


def _state_named(name: str | None) -> tuple[str, str]:
    """('Karnataka', '29') for a state on the GST list; ('', '') for none given."""
    if not name:
        return "", ""
    code = gst_state_code(name)
    if not code:
        raise _field_error("place_of_supply", "unknown_state", "Pick a state from the list.")
    return GST_STATES[code], code


def _invoice_line_text(product_id, item_name: str, description: str) -> str:
    """
    WHAT AN INVOICE LINE SAYS (the owner, 2026-12-15): the ITEM'S NAME first --
    a picked item's line was printing its HSN code alone -- then the line's own
    description, if it adds anything.
    """
    name = (item_name or "").strip()
    if not name and product_id:
        product = ProductCatalog.all_territories.filter(id=product_id).only("name").first()
        name = product.name.strip() if product else ""
    description = (description or "").strip()
    if name and description and description.lower() != name.lower():
        return f"{name} — {description}"[:500]
    return (name or description)[:500]


def order_line_text(line: SalesOrderItem) -> str:
    """What a sales order's line is called wherever its goods go (package, challan)."""
    return _invoice_line_text(line.product_id, line.item_name, line.description)


def _typed_lines(lines: list[dict] | None) -> list[InvoiceItem]:
    """
    A STANDALONE invoice's lines, as typed or picked from Items: a description,
    a quantity of at least 1, a rate, a GST rate. An item named must be an
    active one the person may see.
    """
    if not lines:
        return []  # reported by `missing_for_invoice`, refused by Create
    built = []
    for number, line in enumerate(lines, start=1):
        product_id = line.get("product_id")
        if product_id and not ProductCatalog.objects.filter(id=product_id, is_active=True).exists():
            raise not_found("Item")
        description = _invoice_line_text(product_id, "", line.get("description") or "")
        quantity = int(line.get("quantity") or 0)
        base = Decimal(str(line.get("base_price") or 0))
        margin = Decimal(str(line.get("margin") or 0))
        gst_rate = Decimal(str(line.get("gst_rate") if line.get("gst_rate") is not None else 18))
        if not description:
            raise _field_error(
                "lines", "description", f"Line {number}: pick an item or type a description."
            )
        if quantity < 1:
            raise _field_error("lines", "quantity", f"Line {number} needs a quantity of 1 or more.")
        if base < 0 or margin < 0 or not Decimal("0") <= gst_rate <= Decimal("100"):
            raise _field_error("lines", "amount", f"Line {number}: a negative price or bad tax %.")
        built.append(
            _line(
                product_id or None,
                description[:500],
                (line.get("hsn") or "")[:20],
                (line.get("unit") or "")[:20],
                quantity,
                base,
                margin,
                gst_rate,
            )
        )
    return built


def _line(product_id, description, hsn, unit, quantity, base, margin, gst_rate) -> InvoiceItem:
    """One invoice line in the quote's shape: base, margin %, tax % -> its rate."""
    return InvoiceItem(
        product_id=product_id,
        description=description,
        hsn_code=hsn,
        unit=unit,
        quantity=quantity,
        base_price=_paise(base),
        margin=margin,
        rate=_paise(Decimal(base) * (1 + Decimal(margin) / Decimal("100"))),
        gst_rate=gst_rate,
    )


def prepare_invoice(
    *,
    order_id: uuid.UUID | None = None,
    territory_id: uuid.UUID | None = None,
    company_id: uuid.UUID | None = None,
    contact_id: uuid.UUID | None = None,
    lines: list[dict] | None = None,
    invoice_date: datetime.date | None = None,
    tin: str = "",
    po_number: str = "",
    place_of_supply: str | None = None,
    bank_account_id: uuid.UUID | None = None,
    terms: str | None = None,
    notes: str = "",
    seller_gstin: str | None = None,
    buyer_gstin: str | None = None,
    to_details: dict | None = None,
    shipping_address: str | None = None,
) -> tuple[Invoice, list[InvoiceItem]]:
    """
    THE WHOLE INVOICE, NOT SAVED (the owner, 2026-11-30): what the review page
    shows and what Create saves. From an ORDER: its customer, addresses and
    lines (read-only -- wrong lines mean void the order and redo it), filed at
    the enquiry's territory. STANDALONE: filed at `territory_id` (where the
    person files records), `lines` as typed, and a company and/or contact if
    one was picked -- or neither, for a customer typed as new (the owner,
    2026-12-01). Only invoice details are chosen here -- date, place of supply,
    bank, terms text, notes -- plus a GSTIN that is missing.

    Missing pieces are LEFT BLANK, not refused: the review page shows what is
    still needed, and `create_invoice()` refuses until it is given.

    `to_details` (STANDALONE ONLY -- the owner: "from the invoice page,
    enterable"): the customer as typed on the form -- name, contact person,
    phone, email, billing and shipping address -- over what the company and
    contact say. From an order it is refused: the order's are used.
    """
    order = quote = None
    if order_id:
        order = _get_order(order_id)
        quote = order.quotation
        enquiry = order.enquiry
        if enquiry is not None:
            company, contact = enquiry.customer, enquiry.contact
        else:
            company = order.customer
            contact = company.contacts.filter(is_primary=True).first() if company else None
    else:
        enquiry = None
        company = Customer.objects.filter(id=company_id).first() if company_id else None
        contact = Contact.objects.filter(id=contact_id).first() if contact_id else None
        if company_id and company is None:
            raise not_found("Company")
        if contact_id and contact is None:
            raise not_found("Contact")
        if territory_id is None:
            raise InvalidInputError(message="A standalone invoice needs a territory to file at.")
        if company and contact and contact.customer_id != company.id:
            raise _field_error(
                "contact", "not_of_company", "That contact is not attached to this company."
            )

    if enquiry is not None:
        territory_id = enquiry.territory_id
    elif order is not None:
        territory_id = order.territory_id
    seller = _seller_of(territory_id, quote)
    # OUR DETAILS ARE THE TERRITORY'S, NEVER CHANGED ON AN INVOICE (the owner,
    # 2026-12-01): change them on the territory.
    seller.pop("territory")
    if not seller["seller_gstin"] and seller_gstin:
        typed = _checked_gstin(seller_gstin, "seller_gstin")
        seller.update(seller_gstin=typed, seller_state_code=typed[:2])
        seller["seller_state"] = GST_STATES.get(typed[:2], seller["seller_state"])

    known_gstin = (company.gstin if company else "") or (
        order.gst.upper() if order and is_valid_gstin(order.gst.upper()) else ""
    )
    gstin = known_gstin or _checked_gstin(buyer_gstin, "buyer_gstin")
    if place_of_supply:
        place, place_code = _state_named(place_of_supply)
    else:
        place = _place_of_supply_for(company, gstin)
        place_code = gst_state_code(place)

    if order is not None:
        buyer = {
            "buyer_name": order.customer_name,
            "contact_person": order.contact_person,
            "phone": order.phone,
            "email": order.email,
            "billing_address": order.billing_address,
            "shipping_address": order.shipping_address,
        }
    else:
        # NONE PICKED: THE COMPANY'S FIRST CONTACT IS SHOWN, as on the enquiry
        # page (2026-12-01); printed, not linked.
        shown = contact or (
            Contact.all_territories.filter(customer=company).order_by("created_at").first()
            if company
            else None
        )
        buyer = {
            "buyer_name": company.name if company else (contact.name if contact else ""),
            "contact_person": shown.name if shown else "",
            "phone": shown.phone if shown else "",
            "email": (shown.email if shown else "") or (company.email if company else ""),
            "billing_address": company.address("billing") if company else "",
            "shipping_address": (
                (company.address("shipping") or company.address("billing")) if company else ""
            ),
        }
        for key, value in (to_details or {}).items():
            if key in buyer and value is not None:
                buyer[key] = value.strip()
    # SHIP TO, FOR THIS INVOICE ONLY (the owner, 2026-12-01): where the goods go
    # may differ from the order's or the company's -- typed, or "same as
    # billing" -- and is saved on the invoice alone, either kind.
    if shipping_address is not None:
        buyer["shipping_address"] = shipping_address.strip()

    bank = quote.bank_account if quote is not None else None
    if bank_account_id:
        bank = _bank_for_record(
            bank_account_id,
            territory_id,
            field="bank_account_id",
            kept_id=quote.bank_account_id if quote is not None else None,
        )

    invoice = Invoice(
        enquiry=enquiry,
        sales_order=order,
        company=company,
        contact=contact,
        territory_id=territory_id,
        status=InvoiceStatus.SENT,
        invoice_date=invoice_date or timezone.localdate(),
        tin=(tin or "").strip().upper(),
        po_number=(po_number or "").strip(),
        buyer_gstin=gstin,
        buyer_pan=gstin[2:12] if gstin else "",
        place_of_supply=place,
        place_of_supply_code=place_code,
        bank_account=bank,
        terms=terms if terms is not None else (order.terms if order else ""),
        notes=notes or "",
        **seller,
        **buyer,
    )
    if order is not None:
        items = [
            _line(line.product_id,
                  _invoice_line_text(line.product_id, line.item_name, line.description),
                  line.hsn_code, line.unit, line.quantity,
                  line.locked_base_price, line.locked_margin, line.locked_gst_rate)
            for line in order.items.all()
        ]
    else:
        # R3: every item a standalone invoice names fits its territory.
        assert_lines_fit([line.get("product_id") for line in lines or ()], territory_id)
        items = _typed_lines(lines)
    _work_out_totals(invoice, items)
    invoice._lines_count = len(items)
    return invoice, items


def missing_for_invoice(invoice: Invoice) -> list[str]:
    """What the review page must still ask for before Create can work."""
    from core.organizations.models import Territory

    missing = []
    if not invoice.buyer_name:
        missing.append("buyer_name")
    if not invoice.sales_order_id and not getattr(invoice, "_lines_count", 0):
        missing.append("lines")
    code = Territory.objects.using("default").get(pk=invoice.territory_id).code or ""
    if not is_valid_territory_code(code):
        missing.append("territory_code")
    if not invoice.seller_gstin:
        missing.append("seller_gstin")
    if not invoice.place_of_supply_code:
        missing.append("place_of_supply")
    return missing


@tenant_atomic
def create_invoice(*, actor_user_id: uuid.UUID, **choices) -> Invoice:
    """
    CREATE INVOICE (the owner, 2026-11-30): build it exactly as the review page
    showed it (`prepare_invoice`), refuse anything still missing, then save it
    NUMBERED and final -- and, from an order, move the order to Invoiced and
    make the agent's commission payable (Q102) -- in one transaction.

    A GSTIN typed because it was missing is KEPT WHERE IT BELONGS: the
    territory's on the territory (never borrowed from the one above), the
    customer's on the company. Saving the territory's goes last: it lives in the
    control database, outside this transaction, so a refusal leaves nothing.
    """
    from core.organizations.models import Territory
    from core.organizations.services import set_territory_gstin

    order = None
    if choices.get("order_id"):
        order = _get_order(choices["order_id"])
        if order.enquiry_id:
            _locked_enquiry(order.enquiry_id)
        order = SalesOrder.objects.select_for_update().get(id=order.id)
        existing = _live_invoice(order)
        if existing is not None:
            raise ConflictError(
                code="order_has_invoice",
                message=f"This order already has invoice {existing.invoice_no}.",
            )
        if order.status != SalesOrderStatus.CONFIRMED:
            raise ConflictError(
                code="order_not_confirmed",
                message="Only a confirmed sales order can be invoiced. Confirm it first.",
            )

    invoice, items = prepare_invoice(**choices)
    if order is None:
        # PICKED, OR ADDED AS NEW, THE ENQUIRY'S WAY (the owner, 2026-12-01): a
        # company, a contact, or both -- a new one is made through New Company /
        # New Contact first, never typed onto the invoice alone.
        if invoice.company is None and invoice.contact is None:
            raise _field_error(
                "customer",
                "required",
                "Pick the company or the contact, or add a new one.",
            )
    if not invoice.buyer_name:
        raise _field_error("to_details.buyer_name", "required", "The customer needs a name.")
    if not items:
        raise _field_error("lines", "required", "Add at least one item.")
    territory = Territory.objects.using("default").get(pk=invoice.territory_id)
    if not is_valid_territory_code(territory.code or ""):
        raise InvoiceCodeNotThreeError(territory.display_name, territory.code or "")
    if not invoice.seller_gstin:
        raise _field_error(
            "seller_gstin",
            "seller_gstin_required",
            f"Enter {territory.display_name}'s GSTIN. It is saved on the territory for every "
            "later invoice.",
            message=f"{territory.display_name} has no GSTIN. Enter it to create the invoice.",
        )
    if not invoice.place_of_supply_code:
        raise _field_error(
            "place_of_supply",
            "place_of_supply_required",
            "Pick the state the goods or services are supplied to.",
            message="Pick the place of supply: it decides CGST + SGST or IGST.",
        )

    company = invoice.company
    if company is not None and invoice.buyer_gstin and not company.gstin:
        company.gstin = invoice.buyer_gstin
        company.updated_by_user_id = actor_user_id
        company.save(update_fields=["gstin", "updated_by_user_id", "updated_at"])

    invoice.invoice_no = _generate_invoice_number(invoice.territory_id, invoice.invoice_date)
    invoice.amount_paid = Decimal("0.00")
    invoice.balance_due = invoice.total
    invoice.issued_at = timezone.now()
    invoice.created_by_user_id = actor_user_id
    invoice.save()
    for item in items:
        item.invoice = invoice
        item.created_by_user_id = actor_user_id
        item.save()

    if order is not None:
        if order.enquiry_id:
            _record_change(
                enquiry=order.enquiry,
                document=SalesDocument.INVOICE,
                document_id=invoice.id,
                from_status="",
                to_status=InvoiceStatus.SENT,
                actor_user_id=actor_user_id,
            )
        _move(order, SalesOrderStatus.INVOICED, actor_user_id=actor_user_id)
        # THE AGENT'S COMMISSION IS PAYABLE ONCE THE ORDER IS INVOICED (Q102).
        if order.quotation_id:
            quote = Quotation.objects.get(id=order.quotation_id)
            if (
                quote.commission_amount
                and quote.commission_amount > 0
                and quote.commission_status not in ("PAID", "PARTIALLY_PAID")
            ):
                quote.commission_status = "PAYABLE"
                quote.save(update_fields=["commission_status"])

    # LAST: the territory lives in the control database, outside this transaction.
    if not territory.gstin:
        set_territory_gstin(territory=territory, gstin=invoice.seller_gstin)
    return invoice


def _get_invoice(invoice_id: uuid.UUID) -> Invoice:
    from .selectors import get_invoice

    invoice = get_invoice(invoice_id=invoice_id)
    if not invoice:
        raise not_found("Invoice")
    return invoice


# ---- What Accounts may change on an invoice (it owns returns and credit notes) --


@tenant_atomic
def apply_invoice_credit(
    *, invoice_id: uuid.UUID, amount: Decimal, actor_user_id: uuid.UUID | None, reason: str
) -> Invoice:
    """
    A CREDIT NOTE SETTLES PART OF AN INVOICE, as a payment does: paid / balance /
    status move (Sent -> Partially paid -> Paid) and its sales order follows.
    `credits_applied` keeps how much of that was credit, not money.
    """
    invoice = Invoice.all_territories.select_for_update().filter(pk=invoice_id).first()
    if invoice is None:
        raise not_found("Invoice")
    amount = _paise(amount)
    if invoice.status not in PAYABLE_INVOICE_STATUSES:
        raise InvoiceNotPayableError(invoice.invoice_no, InvoiceStatus(invoice.status).label)
    if amount <= Decimal("0.00") or amount > invoice.balance_due:
        raise InvalidInputError(
            message=f"The credit must be more than 0 and at most {invoice.balance_due} "
            f"(what is due on {invoice.invoice_no})."
        )
    invoice.credits_applied = _paise(invoice.credits_applied + amount)
    invoice.save(update_fields=["credits_applied", "updated_at"])
    _apply_invoice_payment_totals(invoice, delta=amount, actor_user_id=actor_user_id, reason=reason)
    return invoice


def set_invoice_return_status(*, invoice_id: uuid.UUID, return_status: str) -> None:
    """The Returned tag beside an invoice's payment status -- worked out by Accounts."""
    Invoice.all_territories.filter(pk=invoice_id).update(
        return_status=return_status, updated_at=timezone.now()
    )


@tenant_atomic
def void_invoice(
    *, invoice_id: uuid.UUID, actor_user_id: uuid.UUID, reason: str = ""
) -> Invoice:
    """
    VOID: the invoice stays on record with its number (GST: never reused, never
    deleted), an order goes back to Confirmed (so it can be invoiced again) and
    an unpaid commission back to pending. Refused once the agent has been paid
    against the order. Payments Received will refuse here too, once it exists.
    """
    invoice = _get_invoice(invoice_id)
    if invoice.enquiry_id:
        _locked_enquiry(invoice.enquiry_id)
    invoice = Invoice.all_territories.select_for_update().get(id=invoice.id)
    if not (reason or "").strip():
        raise _field_error("reason", "required", "Say why it is voided.")
    if invoice.amount_paid > Decimal("0.00"):
        raise InvoiceHasPaymentsError()
    if invoice.status != InvoiceStatus.SENT:
        raise InvalidStatusMoveError(
            document="invoice",
            from_label=InvoiceStatus(invoice.status).label,
            to_label=InvoiceStatus.VOID.label,
        )
    order = quote = None
    if invoice.sales_order_id:
        order = SalesOrder.objects.select_for_update().get(id=invoice.sales_order_id)
        if order.quotation_id:
            quote = Quotation.objects.get(id=order.quotation_id)
            if quote.commission_status == "PAID" or quote.total_commission_paid > 0:
                raise ConflictError(
                    code="commission_paid",
                    message="The agent's commission on this order has been paid out, so its "
                    "invoice cannot be voided.",
                )

    invoice.status = InvoiceStatus.VOID
    invoice.voided_at = timezone.now()
    invoice.void_reason = reason.strip()
    invoice.updated_by_user_id = actor_user_id
    invoice.save(update_fields=["status", "voided_at", "void_reason", "updated_by_user_id",
                                "updated_at"])
    if order is not None:
        if order.enquiry_id:
            _record_change(
                enquiry=order.enquiry,
                document=SalesDocument.INVOICE,
                document_id=invoice.id,
                from_status=InvoiceStatus.SENT,
                to_status=InvoiceStatus.VOID,
                actor_user_id=actor_user_id,
                reason=invoice.void_reason,
            )
        _move(order, SalesOrderStatus.CONFIRMED, actor_user_id=actor_user_id,
              reason="Invoice voided")
        if quote is not None and quote.commission_status == "PAYABLE":
            quote.commission_status = "PENDING"
            quote.save(update_fields=["commission_status"])
    return invoice


# ============================================================================
# Master Data (Bank Accounts & Products)
# ============================================================================


def _bank_for_record(bank_id, *territories, field: str, kept_id=None) -> BankAccount | None:
    """
    THE ACCOUNT A RECORD NAMES IS ONE OF ITS OWN TERRITORY'S (R4, the owner
    2026-12-19), checked on every save that names one: quote, invoice, payment.
    `kept_id`: the one it already has, which it may keep whatever happened to
    it since. An unknown account and another territory's are refused in the
    same words. A script that decided no place is not held to the territory.

    `territories`: the record's own; for a PAYMENT its invoices' too, as it is
    filed where its recorder works and the money lands in the invoice's account.
    """
    if not bank_id:
        return None
    if kept_id and str(bank_id) == str(kept_id):
        return BankAccount.all_territories.filter(id=bank_id).first()
    banks = BankAccount.all_territories.filter(is_active=True)
    place = item_place.get()
    if place is not NOT_SET and place is not None:
        fits = Q(pk__in=[])
        for territory_id in territories:
            fits |= bank_accounts_at_q(territory_id, place.root_id)
        banks = banks.filter(fits)
    bank = banks.filter(id=bank_id).first()
    if bank is None:
        raise _field_error(
            field,
            "not_for_this_territory",
            "Choose one of the bank accounts of the territory this record is filed at.",
        )
    return bank


def _only_default(bank: BankAccount) -> None:
    """One default per territory: this account's neighbours stop being it."""
    BankAccount.all_territories.filter(territory_id=bank.territory_id, is_default=True).exclude(
        pk=bank.pk
    ).update(is_default=False)


def _get_bank_account(bank_id) -> BankAccount:
    """One the person may change: the manager already hides every other territory's."""
    bank = BankAccount.objects.filter(id=bank_id).first()
    if bank is None:
        raise not_found("Bank account")
    return bank


@tenant_atomic
def create_bank_account(
    *,
    territory_id: uuid.UUID | None,
    actor_user_id: uuid.UUID,
    bank_name: str,
    account_no: str,
    ifsc_code: str,
    branch_name: str = "",
    is_default: bool = False,
    is_active: bool = True,
) -> BankAccount:
    """A new account of `territory_id` (None: the organisation's)."""
    bank = BankAccount.all_territories.create(
        territory_id=territory_id,
        created_by_user_id=actor_user_id,
        bank_name=bank_name,
        account_no=account_no,
        ifsc_code=ifsc_code,
        branch_name=branch_name,
        is_default=is_default,
        is_active=is_active,
    )
    if is_default:
        _only_default(bank)
    return bank


@tenant_atomic
def update_bank_account(
    *, bank_id: uuid.UUID, actor_user_id: uuid.UUID, **updates
) -> BankAccount:
    """Edit one. Its territory is fixed once made."""
    bank = _get_bank_account(bank_id)
    for key, value in updates.items():
        setattr(bank, key, value)
    bank.updated_by_user_id = actor_user_id
    bank.save()
    if updates.get("is_default"):
        _only_default(bank)
    return bank


@tenant_atomic
def delete_bank_account(*, bank_id: uuid.UUID) -> None:
    _get_bank_account(bank_id).delete()


# ---- Items (the owner, 2026-11-27) -------------------------------------------
#
# The Product Catalog is DMS's ITEM LIST. Who sees an item is the territory
# wall plus Items' sharing default, fixed here until the Sharing tab makes it
# editable: an item filed at the ORGANISATION (territory_id NULL) is "Public:
# Read" -- every territory sees it, only organisation-level people change it;
# an item filed at a territory is "Private" -- its territory and those above
# it see and change it (`ProductCatalogManager` does the seeing).

#: What New Item / Edit may set; anything else is not the form's to change.
ITEM_FIELDS = (
    "name",
    "item_code",
    "item_type",
    "unit",
    "hsn_code",
    # Sales information
    "is_sellable",
    "base_price",
    "gst_rate",
    "sales_description",
    # Purchase information
    "is_purchasable",
    "cost_price",
    "purchase_description",
    # Inventory (no accounts)
    "track_inventory",
    "opening_stock",
    "reorder_point",
)


def _clean_item_fields(fields: dict) -> dict:
    cleaned = {key: value for key, value in fields.items() if key in ITEM_FIELDS}
    for key in ("name", "hsn_code", "sales_description", "purchase_description", "unit"):
        if key in cleaned:
            cleaned[key] = (cleaned[key] or "").strip()
    if "item_code" in cleaned:
        # Optional: an empty code is no code (NULL, which may repeat).
        cleaned["item_code"] = (cleaned["item_code"] or "").strip() or None
    if "name" in cleaned and not cleaned["name"]:
        raise InvalidInputError(message="An item needs a name.")
    # "" is no unit -- allowed for a service only (_assert_goods_have_a_unit).
    if "unit" in cleaned and cleaned["unit"] and cleaned["unit"] not in ITEM_UNITS:
        raise InvalidInputError(message="Pick a unit from the list.", unit=cleaned["unit"])
    if "item_type" in cleaned and cleaned["item_type"] not in ItemType.values:
        raise InvalidInputError(message="An item is goods or a service.")
    return cleaned


def _assert_sold_or_bought(item: ProductCatalog) -> None:
    """
    SALES AND PURCHASE INFORMATION (the owner, 2026-11-27): at least one is
    switched on (the database checks it too), and a section switched on has
    its price -- a selling price to quote, a cost price to buy at.
    """
    if not item.is_sellable and not item.is_purchasable:
        raise InvalidInputError(
            message="Tick Sales information, Purchase information, or both.",
            code="item_neither_sold_nor_bought",
        )
    if item.is_sellable and item.base_price is None:
        raise InvalidInputError(message="Give the selling price.", code="selling_price_missing")
    if item.is_purchasable and item.cost_price is None:
        raise InvalidInputError(message="Give the cost price.", code="cost_price_missing")


def _assert_goods_have_a_unit(item: ProductCatalog) -> None:
    """The unit is required for goods and optional for a service (the owner, 2026-11-27)."""
    if item.item_type == ItemType.GOODS and not item.unit:
        raise InvalidInputError(code="unit_missing", message="Goods need a unit.")


def _apply_inventory(
    item: ProductCatalog, *, was_tracked: bool, old_opening_stock: Decimal | None, cleaned: dict
) -> None:
    """
    TRACK INVENTORY (the owner, 2026-11-27), as in Zoho with no accounts:
    goods only; once tracked an item stays tracked; the opening stock is set
    when tracking starts (0 when not given) and is FIXED after; the reorder
    point stays editable. An untracked item carries no stock figures.
    """
    if was_tracked and not item.track_inventory:
        raise ConflictError(
            code="inventory_tracking_stays_on",
            message="Stock is tracked for this item, and tracking cannot be switched off.",
        )
    if not item.track_inventory:
        item.opening_stock = None
        item.reorder_point = None
        return
    if item.item_type != ItemType.GOODS:
        raise InvalidInputError(
            code="inventory_for_goods_only",
            message="Stock is tracked for goods only, not services.",
        )
    if was_tracked:
        given = cleaned.get("opening_stock", old_opening_stock)
        if given is not None and Decimal(str(given)) != old_opening_stock:
            raise ConflictError(
                code="opening_stock_fixed",
                message="The opening stock is fixed once the item is saved.",
            )
        item.opening_stock = old_opening_stock
    elif item.opening_stock is None:
        item.opening_stock = Decimal("0")
    if item.opening_stock < 0:
        raise InvalidInputError(
            code="opening_stock_negative", message="Opening stock cannot be below 0."
        )
    if item.reorder_point is not None and item.reorder_point < 0:
        raise InvalidInputError(
            code="reorder_point_negative", message="The reorder point cannot be below 0."
        )


def _assert_item_code_free(code: str | None, *, except_id: uuid.UUID | None = None) -> None:
    """Unique in the organisation when given, ignoring case (the column's collation)."""
    if not code:
        return
    clash = ProductCatalog.all_territories.filter(item_code__iexact=code)
    if except_id:
        clash = clash.exclude(id=except_id)
    if clash.exists():
        raise ItemCodeTakenError(code)


def _assert_may_change_item(item: ProductCatalog, *, organisation_level: bool) -> None:
    """
    Items' sharing default (2026-11-27): the organisation's items are Public:
    Read -- seen by everyone, changed only at the organisation level; a
    territory's are changed inside its part of the tree (seeing it already
    means being there, `ProductCatalogManager`).
    """
    if item.territory_id is None and not organisation_level:
        raise AuthorizationError(
            code="item_is_the_organisations",
            message="This item belongs to the organisation. Only the organisation can change it.",
        )


def _assert_item_shareable(territory_id, shared: bool) -> None:
    """Only the organisation's own items are shared with territories (R3)."""
    if shared and territory_id is not None:
        raise InvalidInputError(
            field_errors=[
                FieldError(
                    field="shared",
                    code="invalid",
                    detail="Only an organisation item can be shared with territories.",
                )
            ]
        )


def _assert_item_name_free(
    name: str, *, territory_id, shared: bool, except_id: uuid.UUID | None = None
) -> None:
    """
    ITEM NAMES (R3, the owner 2026-12-18), ignoring case: unique within one
    territory (the organisation counts as one); a territory's item never takes
    a SHARED organisation item's name (use that one); and an organisation item
    is not shared under a name a territory's item already has. Two territories
    may each have their own item of the same name.
    """
    others = ProductCatalog.all_territories.filter(name__iexact=name)
    if except_id is not None:
        others = others.exclude(pk=except_id)
    here = (
        others.filter(territory_id__isnull=True)
        if territory_id is None
        else others.filter(territory_id=territory_id)
    )
    if here.exists():
        raise ItemNameTakenError(f"Another item here is already named {name}.")
    if territory_id is not None and others.filter(territory_id__isnull=True, shared=True).exists():
        raise ItemNameTakenError(f"The organisation shares an item named {name}: use that one.")
    if territory_id is None and shared and others.filter(territory_id__isnull=False).exists():
        raise ItemNameTakenError(
            f"A territory already has an item named {name}, so it cannot be shared under that "
            "name."
        )


def assert_item_fits(item: ProductCatalog, territory_id) -> None:
    """
    A LINE PICKS ONLY AN ITEM THAT FITS ITS RECORD'S TERRITORY (R3, the owner
    2026-12-18): that territory's own items and the organisation's shared ones;
    at the organisation, the organisation's. Checked on every record with lines
    -- quote, sales order, invoice, purchase order, work order, service report,
    scheduled maintenance, asset -- for items NEW to the record; lines already
    on it keep theirs. Only inside a request (`item_place` set); a script that
    decided "everything" is not refused.
    """
    place = item_place.get()
    if place is NOT_SET or place is None:
        return
    if item_fits(item, territory_id, place.root_id):
        return
    raise ItemNotForThisTerritoryError(
        f"{item.name} is not one of the items of the territory this record is filed at.",
        item_id=str(item.pk),
    )


def assert_lines_fit(product_ids, territory_id, *, kept=frozenset()) -> None:
    """
    `assert_item_fits()` for every item a set of lines names that is NEW to the
    record. An item the person cannot see is "not found" (404) -- never named.
    """
    new = {str(pid) for pid in product_ids if pid} - {str(pid) for pid in kept if pid}
    if not new:
        return
    seen = list(ProductCatalog.objects.filter(pk__in=new))
    if len(seen) != len(new):
        raise not_found("Item")
    for item in seen:
        assert_item_fits(item, territory_id)


@tenant_atomic
def create_item(
    *,
    territory_id: uuid.UUID | None,
    actor_user_id: uuid.UUID,
    image=None,
    shared: bool = False,
    **fields,
) -> ProductCatalog:
    """
    New Item. Filed at `territory_id`: None for the organisation, else a
    territory (R3). `shared` only on an organisation item. Its name is free
    where it is filed (`_assert_item_name_free()`).
    """
    cleaned = _clean_item_fields(fields)
    if not cleaned.get("name"):
        raise InvalidInputError(message="An item needs a name.")
    _assert_item_shareable(territory_id, shared)
    _assert_item_name_free(cleaned["name"], territory_id=territory_id, shared=shared)
    item = ProductCatalog(
        territory_id=territory_id, shared=shared, created_by_user_id=actor_user_id, **cleaned
    )
    if "base_price" not in cleaned and item.is_sellable:
        item.base_price = None  # not given: _assert_sold_or_bought says so
    _assert_sold_or_bought(item)
    _assert_goods_have_a_unit(item)
    _apply_inventory(item, was_tracked=False, old_opening_stock=None, cleaned=cleaned)
    _assert_item_code_free(item.item_code)
    if image:
        item.image = image
    try:
        with tenant_atomic():
            item.save()
    except IntegrityError:
        raise ItemCodeTakenError(item.item_code or "") from None
    return item


@tenant_atomic
def update_item(
    *,
    item_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    organisation_level: bool,
    image=None,
    remove_image: bool = False,
    shared: bool | None = None,
    **fields,
) -> ProductCatalog:
    """
    Edit Item. An item the person cannot see is 404; one they may only read, 403.
    `shared` (None: unchanged) only on an organisation item; its territory is
    fixed. The name is re-checked when it or sharing changes (R3).
    """
    item = ProductCatalog.objects.filter(id=item_id).first()
    if not item:
        raise not_found("Item")
    _assert_may_change_item(item, organisation_level=organisation_level)
    cleaned = _clean_item_fields(fields)
    if shared is not None:
        _assert_item_shareable(item.territory_id, shared)
    new_shared = item.shared if shared is None else shared
    new_name = cleaned.get("name", item.name)
    if new_name.lower() != item.name.lower() or (new_shared and not item.shared):
        _assert_item_name_free(
            new_name, territory_id=item.territory_id, shared=new_shared, except_id=item.id
        )
    item.shared = new_shared
    if "item_code" in cleaned:
        _assert_item_code_free(cleaned["item_code"], except_id=item.id)
    was_tracked, old_opening_stock = item.track_inventory, item.opening_stock
    for key, value in cleaned.items():
        setattr(item, key, value)
    _assert_sold_or_bought(item)
    _assert_goods_have_a_unit(item)
    _apply_inventory(
        item, was_tracked=was_tracked, old_opening_stock=old_opening_stock, cleaned=cleaned
    )
    if image:
        item.image = image
    elif remove_image:
        item.image = ""
    item.updated_by_user_id = actor_user_id
    try:
        with tenant_atomic():
            item.save()
    except IntegrityError:
        raise ItemCodeTakenError(cleaned.get("item_code") or "") from None
    return item


@tenant_atomic
def set_item_active(
    *, item_id: uuid.UUID, actor_user_id: uuid.UUID, organisation_level: bool, active: bool
) -> ProductCatalog:
    """
    Mark an item inactive, or active again. There is no delete: quotes and
    store orders keep their link to it. An inactive item is not offered on new
    quote lines; lines already written keep it.
    """
    item = ProductCatalog.objects.filter(id=item_id).first()
    if not item:
        raise not_found("Item")
    _assert_may_change_item(item, organisation_level=organisation_level)
    item.is_active = active
    item.updated_by_user_id = actor_user_id
    item.save(update_fields=["is_active", "updated_by_user_id", "updated_at"])
    return item


def _format_file_size(size_bytes: int) -> str:
    if size_bytes >= 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.2f} MB"
    elif size_bytes >= 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes} B"


def _document_for(
    customer_id: uuid.UUID | str | None, quotation_id: uuid.UUID | str | None
) -> tuple[Customer | None, Quotation | None]:
    """
    Who a techno-commercial document is for (the owner, 2026-12-24): one of the customer's
    quotations, or the customer alone, or (neither) nobody. The quotation decides the
    customer; naming somebody else's quotation is refused.
    """
    customer = _get_customer(customer_id)
    if not quotation_id:
        return customer, None
    quotation = (
        Quotation.objects.filter(visible_quotes_q())
        .filter(id=quotation_id)
        .select_related("customer")
        .first()
    )
    if quotation is None:
        raise not_found("Quotation")
    if customer is not None and customer.id != quotation.customer_id:
        raise InvalidInputError(
            message=f"{quotation.quote_no} is not a quotation of {customer.name}."
        )
    return quotation.customer, quotation


def techno_commercial_home(
    *, customer_id: uuid.UUID | str | None, quotation_id: uuid.UUID | str | None
) -> uuid.UUID | None:
    """Where a document for them is filed: where the customer is. None: a general one."""
    customer, _ = _document_for(customer_id, quotation_id)
    return customer.territory_id if customer else None


@tenant_atomic
def create_techno_commercial_document(
    *,
    territory_id: uuid.UUID,
    created_by_user_id: uuid.UUID,
    file,
    title: str,
    notes: str = "",
    customer_id: uuid.UUID | str | None = None,
    quotation_id: uuid.UUID | str | None = None,
    owner_user_id: uuid.UUID | None = None,
) -> TechnoCommercialDocument:
    """`territory_id` is where a GENERAL document goes; one for a customer goes to theirs."""
    customer, quotation = _document_for(customer_id, quotation_id)
    return TechnoCommercialDocument.objects.create(
        territory_id=customer.territory_id if customer else territory_id,
        created_by_user_id=created_by_user_id,
        owner_user_id=owner_user_id or created_by_user_id,
        file=file,
        title=title,
        file_name=getattr(file, "name", "document"),
        file_size=_format_file_size(getattr(file, "size", 0)),
        mime_type=getattr(file, "content_type", ""),
        notes=notes,
        customer=customer,
        quotation=quotation,
        quote_number=quotation.quote_no if quotation else "",
    )


@tenant_atomic
def update_techno_commercial_document(
    *,
    document_id: uuid.UUID | str,
    actor_user_id: uuid.UUID,
    is_manager_or_admin: bool = True,
    **updates,
) -> TechnoCommercialDocument:
    """
    `customer_id` / `quotation_id`: sent (even None) sets it, left out keeps it -- and what is
    kept is not looked up, so a colleague who cannot see the quotation may edit the title.
    """
    doc = TechnoCommercialDocument.objects.filter(id=document_id).first()
    if not doc:
        raise not_found("TechnoCommercialDocument")

    # First, as it may refuse: the old file is deleted from the disk below.
    if "customer_id" in updates or "quotation_id" in updates:
        _change_who_it_is_for(doc, updates)

    file = updates.pop("file", None)
    owner = updates.pop(OWNER_FIELD, None)
    if file:
        if doc.file:
            try:
                doc.file.delete(save=False)
            except Exception:
                logger.warning("Could not delete old file for document %s", doc.id, exc_info=True)
        doc.file = file
        doc.file_name = getattr(file, "name", doc.file_name)
        doc.file_size = _format_file_size(getattr(file, "size", 0))
        doc.mime_type = getattr(file, "content_type", doc.mime_type)

    for key in ("title", "notes"):
        if key in updates:
            setattr(doc, key, updates[key])

    doc.updated_by_user_id = actor_user_id
    set_owner(doc, owner)
    doc.save()
    return doc


def _change_who_it_is_for(doc: TechnoCommercialDocument, updates: dict) -> None:
    before = doc.customer_id
    customer_given, quotation_given = "customer_id" in updates, "quotation_id" in updates
    customer_id, quotation_id = updates.pop("customer_id", None), updates.pop("quotation_id", None)

    if quotation_given:
        customer, quotation = _document_for(customer_id, quotation_id)
        if quotation is None and not customer_given:
            customer = doc.customer
        doc.quote_number = quotation.quote_no if quotation else ""
    else:
        customer, quotation = _get_customer(customer_id), doc.quotation
        if quotation is not None and (customer is None or customer.id != quotation.customer_id):
            raise InvalidInputError(
                message=f"This document is on {quotation.quote_no}. Take it off that quotation "
                "to change its customer."
            )

    doc.customer, doc.quotation = customer, quotation
    if customer_given or doc.customer_id != before:
        # The old site, or a typed name, was the old customer's.
        if doc.customer_id != before or customer is None:
            doc.site, doc.site_name = None, ""
        if customer is not None:
            doc.territory_id = customer.territory_id


@tenant_atomic
def delete_techno_commercial_document(
    *,
    document_id: uuid.UUID | str,
    actor_user_id: uuid.UUID,
    is_manager_or_admin: bool = True,
) -> None:
    doc = TechnoCommercialDocument.objects.filter(id=document_id).first()
    if not doc:
        raise not_found("TechnoCommercialDocument")

    if doc.file:
        try:
            doc.file.delete(save=False)
        except Exception:
            logger.warning("Could not delete file for document %s", doc.id, exc_info=True)

    doc.delete()


@tenant_atomic
def record_commission_payment(
    *,
    quote_id: uuid.UUID,
    payment_ref: str,
    actor_user_id: uuid.UUID,
    territory_id: uuid.UUID | None = None,
    amount: Decimal | float | None = None,
    paid_at=None,
    notes: str = "",
    proof_files: list | None = None,
) -> Quotation:
    import datetime

    from django.utils import timezone
    from django.utils.dateparse import parse_date, parse_datetime

    # A quote the caller may see (`visible_quotes_q()`: its own people, or its
    # enquiry's); `Quotation.objects` is the territory wall alone.
    quote = Quotation.objects.filter(id=quote_id).filter(visible_quotes_q()).first()
    if not quote:
        raise not_found("Quotation")

    if isinstance(paid_at, str):
        parsed = parse_datetime(paid_at) or parse_date(paid_at)
        if parsed:
            if isinstance(parsed, datetime.date) and not isinstance(parsed, datetime.datetime):
                now = timezone.make_aware(datetime.datetime.combine(parsed, datetime.time.min))
            elif timezone.is_naive(parsed):
                now = timezone.make_aware(parsed)
            else:
                now = parsed
        else:
            now = timezone.now()
    else:
        now = paid_at or timezone.now()

    already_paid = sum((p.amount for p in quote.payouts.all()), Decimal("0"))
    remaining_balance = max(Decimal("0"), quote.commission_amount - already_paid)

    if remaining_balance <= 0:
        raise ConflictError(code="already_paid", message="This commission is already fully paid.")
    # PAYABLE ONLY ONCE THE DEAL IS INVOICED (Q102). The screen offered Record
    # Payout on a Pending commission too, and this paid it (found 2026-12-16).
    if quote.commission_status not in ("PAYABLE", "PARTIALLY_PAID"):
        raise ConflictError(
            code="commission_not_payable",
            message=f"The commission on {quote.quote_no} is payable once its sales order is "
            "invoiced.",
        )

    if amount is not None:
        installment_amount = _paise(amount)
    else:
        installment_amount = remaining_balance

    if installment_amount > remaining_balance:
        # Refused, not quietly cut down: the payer must see what is owed.
        raise InvalidInputError(
            message=f"Only {remaining_balance} is left to pay on this commission."
        )

    if installment_amount <= 0:
        raise ConflictError(code="invalid_amount", message="Payment amount must be greater than 0.")

    # Create the payout installment
    payout = AgentPayout.objects.create(
        territory_id=territory_id or quote.territory_id,
        quotation=quote,
        payout_type="COMMISSION",
        agent_id=quote.agent_id,
        agent_name=quote.agent_name,
        amount=installment_amount,
        payment_ref=payment_ref,
        paid_at=now,
        notes=notes,
        created_by_user_id=actor_user_id,
    )

    # Attach proof files if any
    if proof_files:
        for f in proof_files:
            AgentPayoutAttachment.objects.create(
                territory_id=territory_id or quote.territory_id,
                payout=payout,
                file=f,
                file_name=getattr(f, "name", ""),
                file_size=getattr(f, "size", 0),
                mime_type=getattr(f, "content_type", ""),
            )

    # Re-calculate total paid so far
    total_paid = sum((p.amount for p in quote.payouts.all()), Decimal("0"))
    quote.commission_payment_ref = payment_ref
    quote.commission_paid_at = now
    quote.updated_by_user_id = actor_user_id

    if total_paid >= quote.commission_amount:
        quote.commission_status = "PAID"
    else:
        quote.commission_status = "PARTIALLY_PAID"

    quote.save(
        update_fields=[
            "commission_status",
            "commission_payment_ref",
            "commission_paid_at",
            "updated_by_user_id",
        ]
    )
    return quote


@tenant_atomic
def record_lead_fee_payment(
    *,
    enquiry_id: uuid.UUID,
    payment_ref: str,
    actor_user_id: uuid.UUID,
    territory_id: uuid.UUID | None = None,
    amount: Decimal | float | None = None,
    paid_at=None,
    notes: str = "",
    proof_files: list | None = None,
) -> Enquiry:
    import datetime

    from django.utils import timezone
    from django.utils.dateparse import parse_date, parse_datetime

    enquiry = Enquiry.objects.filter(id=enquiry_id).first()
    if not enquiry:
        raise not_found("Enquiry")

    if isinstance(paid_at, str):
        parsed = parse_datetime(paid_at) or parse_date(paid_at)
        if parsed:
            if isinstance(parsed, datetime.date) and not isinstance(parsed, datetime.datetime):
                now = timezone.make_aware(datetime.datetime.combine(parsed, datetime.time.min))
            elif timezone.is_naive(parsed):
                now = timezone.make_aware(parsed)
            else:
                now = parsed
        else:
            now = timezone.now()
    else:
        now = paid_at or timezone.now()

    already_paid = sum((p.amount for p in enquiry.lead_fee_payouts.all()), Decimal("0"))
    remaining_balance = max(Decimal("0"), enquiry.lead_fee - already_paid)

    if remaining_balance <= 0:
        raise ConflictError(code="already_paid", message="This lead fee is already fully paid.")

    if amount is not None:
        installment_amount = _paise(amount)
    else:
        installment_amount = remaining_balance

    if installment_amount > remaining_balance:
        raise InvalidInputError(
            message=f"Only {remaining_balance} is left to pay on this lead fee."
        )

    if installment_amount <= 0:
        raise ConflictError(code="invalid_amount", message="Payment amount must be greater than 0.")

    payout = AgentPayout.objects.create(
        territory_id=territory_id or enquiry.territory_id,
        enquiry=enquiry,
        payout_type="LEAD_FEE",
        agent_id=enquiry.agent_id,
        agent_name=enquiry.agent_name,
        amount=installment_amount,
        payment_ref=payment_ref,
        paid_at=now,
        notes=notes,
        created_by_user_id=actor_user_id,
    )

    if proof_files:
        for f in proof_files:
            AgentPayoutAttachment.objects.create(
                territory_id=territory_id or enquiry.territory_id,
                payout=payout,
                file=f,
                file_name=getattr(f, "name", ""),
                file_size=getattr(f, "size", 0),
                mime_type=getattr(f, "content_type", ""),
            )

    total_paid = sum((p.amount for p in enquiry.lead_fee_payouts.all()), Decimal("0"))
    enquiry.lead_fee_payment_ref = payment_ref
    enquiry.lead_fee_paid_at = now
    enquiry.updated_by_user_id = actor_user_id

    if total_paid >= enquiry.lead_fee:
        enquiry.lead_fee_status = "PAID"
    else:
        enquiry.lead_fee_status = "PARTIALLY_PAID"

    enquiry.save(
        update_fields=[
            "lead_fee_status",
            "lead_fee_payment_ref",
            "lead_fee_paid_at",
            "updated_by_user_id",
        ]
    )
    return enquiry


# ============================================================================
# Payments Received (customer receipts allocated against open invoices)
# ============================================================================


def sync_order_status(order: SalesOrder, *, actor_user_id: uuid.UUID | None) -> SalesOrder:
    """Keep a sales order's INVOICED/PARTIALLY_PAID/PAID status in sync with its live invoice."""
    live = _live_invoice(order)
    if live is None:
        return order
    if live.status == InvoiceStatus.PAID:
        target = SalesOrderStatus.PAID
    elif live.status == InvoiceStatus.PARTIALLY_PAID:
        target = SalesOrderStatus.PARTIALLY_PAID
    else:
        target = SalesOrderStatus.INVOICED

    if (
        order.status
        in (
            SalesOrderStatus.INVOICED,
            SalesOrderStatus.PARTIALLY_PAID,
            SalesOrderStatus.PAID,
        )
        and order.status != target
    ):
        _move(order, target, actor_user_id=actor_user_id)
    return order


def _generate_payment_number(territory_id: uuid.UUID, payment_date: datetime.date) -> str:
    """PAY/<3-char CODE>/<FY4>/<NNNN>, e.g. PAY/DLM/2627/0001."""
    from core.organizations.models import Territory

    territory = Territory.objects.using("default").get(pk=territory_id)
    code = territory.code or ""
    if not is_valid_territory_code(code):
        raise PaymentCodeNotThreeError(territory.display_name, code)
    head = f"PAY/{code}/{_invoice_fy(payment_date)}/"
    return _next_in_series(PaymentReceived, "payment_no", head, territory_id)


def _get_payment(payment_id: uuid.UUID | str) -> PaymentReceived:
    from .selectors import get_payment

    payment = get_payment(payment_id=payment_id)
    if not payment:
        raise not_found("Payment")
    return payment


def _apply_invoice_payment_totals(
    invoice: Invoice,
    *,
    delta: Decimal,
    actor_user_id: uuid.UUID | None,
    reason: str = "",
) -> None:
    """Update invoice amount_paid, balance_due, and status from a payment delta."""
    prev_status = invoice.status
    new_paid = _paise(invoice.amount_paid + delta)
    if new_paid < Decimal("0.00"):
        new_paid = Decimal("0.00")
    new_balance = _paise(invoice.total - new_paid)
    if new_balance < Decimal("0.00"):
        new_balance = Decimal("0.00")

    if new_paid == Decimal("0.00"):
        new_status = InvoiceStatus.SENT
    elif new_balance == Decimal("0.00"):
        new_status = InvoiceStatus.PAID
    else:
        new_status = InvoiceStatus.PARTIALLY_PAID

    invoice.amount_paid = new_paid
    invoice.balance_due = new_balance
    invoice.status = new_status
    invoice.updated_by_user_id = actor_user_id
    invoice.save(
        update_fields=["amount_paid", "balance_due", "status", "updated_by_user_id", "updated_at"]
    )
    if invoice.enquiry_id and prev_status != new_status:
        _record_change(
            enquiry=invoice.enquiry,
            document=SalesDocument.INVOICE,
            document_id=invoice.id,
            from_status=prev_status,
            to_status=new_status,
            actor_user_id=actor_user_id,
            reason=reason,
        )
    if invoice.sales_order_id:
        order = SalesOrder.objects.select_for_update().get(id=invoice.sales_order_id)
        sync_order_status(order, actor_user_id=actor_user_id)


@tenant_atomic
def record_payment(
    *,
    actor_user_id: uuid.UUID,
    territory_id: uuid.UUID | None = None,
    amount: Decimal | str | float,
    payment_date: datetime.date | None = None,
    mode: str = PaymentMode.BANK_TRANSFER,
    reference_no: str = "",
    deposit_kind: str = DepositKind.BANK,
    bank_account_id: uuid.UUID | str | None = None,
    bank_charges: Decimal | str | float = 0,
    company_id: uuid.UUID | str | None = None,
    contact_id: uuid.UUID | str | None = None,
    allocations: list[dict] | None = None,
    notes: str = "",
    proof_files: list | None = None,
) -> PaymentReceived:
    """
    Record a customer payment allocated to one or more open invoices.
    No advances / overpayments in v1: sum(allocations) must equal `amount`.
    """
    day = payment_date or timezone.localdate()
    try:
        amount_dec = _paise(amount)
    except Exception as exc:
        raise InvalidInputError(message="Enter a valid payment amount.") from exc
    if amount_dec <= Decimal("0.00"):
        raise _field_error("amount", "positive", "Payment amount must be greater than 0.")

    try:
        charges_dec = _paise(bank_charges or 0)
    except Exception as exc:
        raise InvalidInputError(message="Enter valid bank charges.") from exc
    if charges_dec < Decimal("0.00"):
        raise _field_error("bank_charges", "non_negative", "Bank charges cannot be negative.")

    if mode not in PaymentMode.values:
        raise _field_error("mode", "invalid", "Choose a valid payment mode.")
    if deposit_kind not in DepositKind.values:
        raise _field_error("deposit_kind", "invalid", "Choose a valid deposit destination.")

    bank = None
    if deposit_kind == DepositKind.BANK:
        if not bank_account_id:
            raise _field_error(
                "bank_account_id", "required", "Select the bank account where money landed."
            )

    if not allocations:
        raise InvalidPaymentAllocationError(
            message="Allocate this payment to at least one open invoice."
        )

    parsed_allocs: list[tuple[uuid.UUID, Decimal]] = []
    seen_invoices: set[uuid.UUID] = set()
    for row in allocations:
        inv_id = row.get("invoice_id")
        if not inv_id:
            raise InvalidPaymentAllocationError(message="Each allocation needs an invoice.")
        inv_uuid = uuid.UUID(str(inv_id))
        if inv_uuid in seen_invoices:
            raise InvalidPaymentAllocationError(
                message="An invoice cannot appear more than once in the same payment."
            )
        seen_invoices.add(inv_uuid)
        try:
            alloc_amt = _paise(row.get("amount", 0))
        except Exception as exc:
            raise InvalidPaymentAllocationError(message="Enter a valid allocation amount.") from exc
        if alloc_amt <= Decimal("0.00"):
            raise InvalidPaymentAllocationError(
                message="Each invoice allocation must be greater than 0."
            )
        parsed_allocs.append((inv_uuid, alloc_amt))

    total_allocated = _paise(sum((amt for _, amt in parsed_allocs), Decimal("0.00")))
    if total_allocated != amount_dec:
        raise InvalidPaymentAllocationError(
            message=(
                f"Allocated total ({total_allocated}) must equal Amount Received ({amount_dec}). "
                "Advances and overpayments are not supported yet."
            )
        )

    # Verify caller has visibility on every target invoice, then lock deterministically.
    for inv_uuid, _ in parsed_allocs:
        _get_invoice(inv_uuid)
    locked_by_id = {
        inv.id: inv
        for inv in Invoice.all_territories.select_for_update()
        .filter(id__in=[inv_uuid for inv_uuid, _ in parsed_allocs])
        .order_by("id")
    }
    if len(locked_by_id) != len(parsed_allocs):
        raise not_found("Invoice")

    company = Customer.objects.filter(id=company_id).first() if company_id else None
    contact = Contact.objects.filter(id=contact_id).first() if contact_id else None
    if company_id and company is None:
        raise not_found("Company")
    if contact_id and contact is None:
        raise not_found("Contact")
    if company and contact and contact.customer_id != company.id:
        raise _field_error(
            "contact", "not_of_company", "That contact is not attached to this company."
        )

    # Infer customer from first invoice if not explicitly supplied.
    first_inv = locked_by_id[parsed_allocs[0][0]]
    if company is None and contact is None:
        company = first_inv.company
        contact = first_inv.contact
    customer_name = (
        (company.name if company else "")
        or (contact.name if contact else "")
        or first_inv.buyer_name
    )

    for inv_uuid, alloc_amt in parsed_allocs:
        inv = locked_by_id[inv_uuid]
        if inv.status not in PAYABLE_INVOICE_STATUSES:
            raise InvoiceNotPayableError(inv.invoice_no, InvoiceStatus(inv.status).label)
        if alloc_amt > inv.balance_due:
            raise InvalidPaymentAllocationError(
                message=(
                    f"Allocation ({alloc_amt}) exceeds balance due ({inv.balance_due}) "
                    f"for invoice {inv.invoice_no}."
                )
            )
        if company is not None and inv.company_id and inv.company_id != company.id:
            raise InvalidPaymentAllocationError(
                message=f"Invoice {inv.invoice_no} belongs to a different company."
            )
        if (
            company is None
            and contact is not None
            and inv.contact_id
            and inv.contact_id != contact.id
        ):
            raise InvalidPaymentAllocationError(
                message=f"Invoice {inv.invoice_no} belongs to a different contact."
            )

    file_territory_id = territory_id or first_inv.territory_id
    if deposit_kind == DepositKind.BANK:
        bank = _bank_for_record(
            bank_account_id,
            file_territory_id,
            *{inv.territory_id for inv in locked_by_id.values()},
            field="bank_account_id",
        )
    payment_no = _generate_payment_number(file_territory_id, day)

    payment = PaymentReceived.objects.create(
        territory_id=file_territory_id,
        company=company,
        contact=contact,
        customer_name=customer_name,
        payment_no=payment_no,
        status=PaymentStatus.RECORDED,
        payment_date=day,
        amount=amount_dec,
        bank_charges=charges_dec,
        mode=mode,
        reference_no=(reference_no or "").strip(),
        deposit_kind=deposit_kind,
        bank_account=bank,
        notes=(notes or "").strip(),
        recorded_at=timezone.now(),
        created_by_user_id=actor_user_id,
    )

    for inv_uuid, alloc_amt in parsed_allocs:
        inv = locked_by_id[inv_uuid]
        PaymentAllocation.objects.create(
            territory_id=file_territory_id,
            payment=payment,
            invoice=inv,
            amount=alloc_amt,
            created_by_user_id=actor_user_id,
        )
        _apply_invoice_payment_totals(
            inv,
            delta=alloc_amt,
            actor_user_id=actor_user_id,
            reason=f"Payment {payment.payment_no}",
        )

    if proof_files:
        for f in proof_files:
            PaymentAttachment.objects.create(
                territory_id=file_territory_id,
                payment=payment,
                file=f,
                file_name=getattr(f, "name", ""),
                file_size=getattr(f, "size", 0),
                mime_type=getattr(f, "content_type", ""),
                created_by_user_id=actor_user_id,
            )

    return payment


@tenant_atomic
def void_payment(
    *, payment_id: uuid.UUID, actor_user_id: uuid.UUID, reason: str = ""
) -> PaymentReceived:
    """
    Void a recorded payment: keeps its number on record, reverses every
    invoice allocation (moving Paid/Partially paid back to Partially paid/Sent),
    and re-syncs any linked sales orders.
    """
    payment = _get_payment(payment_id)
    payment = PaymentReceived.all_territories.select_for_update().get(id=payment.id)
    if not (reason or "").strip():
        raise _field_error("reason", "required", "Say why it is voided.")
    if payment.status == PaymentStatus.VOID:
        raise PaymentAlreadyVoidError()

    allocations = list(
        PaymentAllocation.all_territories.filter(payment=payment).order_by("invoice_id")
    )
    inv_ids = [a.invoice_id for a in allocations]
    locked_invoices = {
        inv.id: inv
        for inv in Invoice.all_territories.select_for_update().filter(id__in=inv_ids).order_by("id")
    }

    payment.status = PaymentStatus.VOID
    payment.voided_at = timezone.now()
    payment.void_reason = reason.strip()
    payment.updated_by_user_id = actor_user_id
    payment.save(
        update_fields=["status", "voided_at", "void_reason", "updated_by_user_id", "updated_at"]
    )

    for alloc in allocations:
        inv = locked_invoices[alloc.invoice_id]
        _apply_invoice_payment_totals(
            inv,
            delta=-alloc.amount,
            actor_user_id=actor_user_id,
            reason=f"Payment {payment.payment_no} voided: {payment.void_reason}",
        )

    return payment


@tenant_atomic
def add_payment_attachment(
    *, payment_id: uuid.UUID, actor_user_id: uuid.UUID, file
) -> PaymentAttachment:
    """Attach a proof file to an existing recorded payment."""
    payment = _get_payment(payment_id)
    if payment.status == PaymentStatus.VOID:
        raise PaymentAlreadyVoidError()
    return PaymentAttachment.objects.create(
        territory_id=payment.territory_id,
        payment=payment,
        file=file,
        file_name=getattr(file, "name", ""),
        file_size=getattr(file, "size", 0),
        mime_type=getattr(file, "content_type", ""),
        created_by_user_id=actor_user_id,
    )


# ============================================================================
# Packaging (package slips created from non-AMC won sales orders)
# ============================================================================


def _generate_package_number(territory_id: uuid.UUID, package_date: datetime.date) -> str:
    """PKG/<3-char CODE>/<FY4>/<NNNN>, e.g. PKG/DLM/2627/0001."""
    from core.organizations.models import Territory

    territory = Territory.objects.using("default").get(pk=territory_id)
    code = territory.code or ""
    if not is_valid_territory_code(code):
        raise PackageCodeNotThreeError(territory.display_name, code)
    head = f"PKG/{code}/{_invoice_fy(package_date)}/"
    return _next_in_series(Package, "package_no", head, territory_id)


def _get_package(package_id: uuid.UUID | str) -> Package:
    from .selectors import get_package

    package = get_package(package_id=package_id)
    if not package:
        raise not_found("Package")
    return package


@tenant_atomic
def create_package(
    *,
    actor_user_id: uuid.UUID,
    order_id: uuid.UUID | str,
    package_date: datetime.date | None = None,
    shipping_address: str | None = None,
    notes: str = "",
    lines: list[dict] | None = None,
) -> Package:
    """
    Create a numbered package slip from a won non-AMC SalesOrder.
    Supports partial or full quantities per SalesOrderItem.
    """
    from .selectors import packed_quantities_for_order

    order = _get_order(order_id)
    if order.enquiry_id:
        _locked_enquiry(order.enquiry_id)
    order = SalesOrder.all_territories.select_for_update().get(id=order.id)

    if order.order_type == QuoteType.AMC:
        raise OrderNotPackableError(
            message="AMC sales orders are service contracts and cannot be packaged."
        )
    if order.status not in WON_ORDER_STATUSES:
        raise OrderNotPackableError(
            message="Only confirmed, invoiced, or paid sales orders can be packaged."
        )

    if not lines:
        raise InvalidPackageQuantityError(message="Add at least one item to pack.")

    order_items = {item.id: item for item in order.items.all()}
    packed_so_far = packed_quantities_for_order(order.id)

    parsed_lines: list[tuple[SalesOrderItem, int]] = []
    seen_items: set[uuid.UUID] = set()
    for row in lines:
        raw_id = row.get("order_item_id")
        if not raw_id:
            raise InvalidPackageQuantityError(message="Each packed line needs an order item.")
        item_uuid = uuid.UUID(str(raw_id))
        if item_uuid in seen_items:
            raise InvalidPackageQuantityError(
                message="Each sales order line can appear only once per package."
            )
        seen_items.add(item_uuid)

        order_item = order_items.get(item_uuid)
        if order_item is None:
            raise InvalidPackageQuantityError(
                message="One of the selected items does not belong to this sales order."
            )
        try:
            qty = int(row.get("quantity", 0))
        except (TypeError, ValueError) as exc:
            raise InvalidPackageQuantityError(message="Enter a whole-number quantity.") from exc
        if qty <= 0:
            raise InvalidPackageQuantityError(
                message=f"Quantity to pack for {order_line_text(order_item)} must be more than 0."
            )
        remaining = order_item.quantity - packed_so_far.get(order_item.id, 0)
        if qty > remaining:
            raise InvalidPackageQuantityError(
                message=(
                    f"Cannot pack {qty} of {order_line_text(order_item)}; "
                    f"only {remaining} remaining."
                )
            )
        parsed_lines.append((order_item, qty))

    customer = order.customer or (order.enquiry.customer if order.enquiry_id else None)
    if customer is None:
        raise OrderNotPackableError(message="This sales order has no customer attached.")

    day = package_date or timezone.localdate()
    package_no = _generate_package_number(order.territory_id, day)
    ship_to = (
        shipping_address.strip()
        if shipping_address is not None
        else (order.shipping_address or order.billing_address or "")
    )

    package = Package.objects.create(
        territory_id=order.territory_id,
        sales_order=order,
        customer=customer,
        package_no=package_no,
        status=PackageStatus.PACKED,
        package_date=day,
        shipping_address=ship_to,
        notes=(notes or "").strip(),
        packed_at=timezone.now(),
        created_by_user_id=actor_user_id,
    )

    for order_item, qty in parsed_lines:
        PackageItem.objects.create(
            territory_id=order.territory_id,
            package=package,
            order_item=order_item,
            # The item's NAME first (2026-12-23): a picked item's line often has no
            # description of its own, and the slip then showed only its HSN.
            description=order_line_text(order_item),
            hsn_code=order_item.hsn_code,
            unit=order_item.unit,
            quantity=qty,
            created_by_user_id=actor_user_id,
        )

    return package


@tenant_atomic
def void_package(
    *, package_id: uuid.UUID | str, actor_user_id: uuid.UUID, reason: str = ""
) -> Package:
    """Void a packed package slip, restoring remaining quantities on the sales order."""
    package = _get_package(package_id)
    package = Package.all_territories.select_for_update().get(id=package.id)
    if not (reason or "").strip():
        raise _field_error("reason", "required", "Say why it is voided.")
    if package.status == PackageStatus.VOID:
        raise PackageAlreadyVoidError()

    package.status = PackageStatus.VOID
    package.voided_at = timezone.now()
    package.void_reason = reason.strip()
    package.updated_by_user_id = actor_user_id
    package.save(
        update_fields=["status", "voided_at", "void_reason", "updated_by_user_id", "updated_at"]
    )
    return package
