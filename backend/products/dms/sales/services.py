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
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db import IntegrityError
from django.utils import timezone

from config.transactions import tenant_atomic
from shared.exceptions import AuthorizationError, ConflictError, InvalidInputError, not_found

from .exceptions import CustomerNameTakenError, ItemCodeTakenError, TerritoryNeedsACodeError
from .models import (
    ITEM_UNITS,
    AgentPayout,
    AgentPayoutAttachment,
    BankAccount,
    ConfirmedSite,
    Customer,
    Enquiry,
    EnquiryStatus,
    Followup,
    ItemType,
    ProductCatalog,
    Quotation,
    QuotationItem,
    QuotationStatus,
    QuoteReferenceType,
    QuoteType,
    TechnoCommercialDocument,
)
from .signals import amc_quote_unconfirmed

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


# The fields Sales -> Customers may set; anything else is not the screen's to change.
CUSTOMER_FIELDS = ("name", "contact_person", "phone", "email", "address", "pincode")


def _clean_customer_fields(fields: dict) -> dict:
    return {key: (value or "").strip() for key, value in fields.items() if key in CUSTOMER_FIELDS}


def _assert_customer_name_free(
    *, territory_id: uuid.UUID, name: str, except_id: uuid.UUID | None = None
) -> None:
    """
    One customer per name per territory, ignoring case (the enquiry form's rule too).

    `all_territories`, ON PURPOSE: the clash is with EVERY customer at that
    territory, including a colleague's the people test hides (C72 piece 4; the
    owner, 2026-11-28). The refusal says only that the name is taken there.
    """
    clash = Customer.all_territories.filter(territory_id=territory_id, name__iexact=name)
    if except_id:
        clash = clash.exclude(id=except_id)
    if clash.exists():
        raise CustomerNameTakenError(name)


@tenant_atomic
def create_customer(*, territory_id: uuid.UUID, actor_user_id: uuid.UUID, **fields) -> Customer:
    """Sales -> Customers -> New Customer: a customer filed at `territory_id`."""
    cleaned = _clean_customer_fields(fields)
    name = cleaned.get("name", "")
    if not name:
        raise InvalidInputError(message="A customer needs a name.")
    _assert_customer_name_free(territory_id=territory_id, name=name)
    try:
        with tenant_atomic():
            return Customer.objects.create(
                territory_id=territory_id, created_by_user_id=actor_user_id, **cleaned
            )
    except IntegrityError:
        # The same name created at the same moment by somebody else.
        raise CustomerNameTakenError(name) from None


@tenant_atomic
def update_customer(*, customer_id: uuid.UUID, actor_user_id: uuid.UUID, **fields) -> Customer:
    """
    Sales -> Customers -> Edit. Changes the customer only: enquiries and quotes
    keep the details they were written with (they are snapshots, on purpose).
    """
    customer = Customer.objects.filter(id=customer_id).first()
    if not customer:
        raise not_found("Customer")
    cleaned = _clean_customer_fields(fields)
    if "name" in cleaned:
        if not cleaned["name"]:
            raise InvalidInputError(message="A customer needs a name.")
        _assert_customer_name_free(
            territory_id=customer.territory_id, name=cleaned["name"], except_id=customer.id
        )
    for key, value in cleaned.items():
        setattr(customer, key, value)
    customer.updated_by_user_id = actor_user_id
    try:
        with tenant_atomic():
            customer.save()
    except IntegrityError:
        raise CustomerNameTakenError(cleaned.get("name", customer.name)) from None
    return customer


@tenant_atomic
def create_enquiry(
    *,
    territory_id: uuid.UUID,
    created_by_user_id: uuid.UUID,
    customer_id: uuid.UUID | None = None,
    customer_name: str = "",
    remarks: str = "",
    followup_remarks: str | None = "",
    followup_next_date: str | None = None,
    agent_id: uuid.UUID | None = None,
    agent_name: str = "",
    lead_fee: float = 0,
) -> Enquiry:
    """
    Record a new enquiry for a customer, and its initial followup.

    The customer is picked (`customer_id`) -- the New Enquiry page's way -- or
    named (`customer_name`): the customer of that name at the territory, made
    if new (one per name per territory, the owner's rule). Its contact details
    are the customer's (2026-11-27); the enquiry keeps none of its own.
    """
    clean_name = (customer_name or "").strip()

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
        raise InvalidInputError(message="Choose the customer this enquiry is for.")

    lead_fee_status = "DUE" if lead_fee and float(lead_fee) > 0 else "NONE"
    enquiry = Enquiry.objects.create(
        territory_id=territory_id,
        enquiry_no=_generate_enquiry_number(territory_id),
        created_by_user_id=created_by_user_id,
        customer=customer,
        remarks=remarks,
        status=EnquiryStatus.PENDING,
        agent_id=agent_id,
        agent_name=agent_name,
        lead_fee=lead_fee,
        lead_fee_status=lead_fee_status,
    )

    if followup_remarks or followup_next_date:
        Followup.objects.create(
            enquiry=enquiry,
            created_by_user_id=created_by_user_id,
            remarks=followup_remarks or "",
            next_followup_date=followup_next_date if followup_next_date else None,
        )

    return enquiry


def _order_quote(enquiry: Enquiry) -> Quotation | None:
    """
    The quote the enquiry was won on, read fresh from the database: its machine
    (STANDARD) quote with status CONFIRMED (2026-11-27: the enquiry keeps no
    copy). `Enquiry.confirmed_quote` is the same rule for reading screens.
    """
    return (
        Quotation.objects.filter(enquiry=enquiry, status=QuotationStatus.CONFIRMED)
        .exclude(quote_type=QuoteType.AMC)
        .first()
    )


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

    customer_id = updates.pop("customer_id", None)
    if (
        customer_id
        and str(customer_id) != str(enquiry.customer_id)
        and ConfirmedSite.objects.filter(enquiry=enquiry, is_active=True).exists()
    ):
        # A WON ENQUIRY KEEPS ITS CUSTOMER (the owner, 2026-11-27): its order
        # reads the customer through it, so changing it would hand the order,
        # its service history and its AMC to somebody else.
        raise ConflictError(
            code="customer_locked",
            message="This enquiry has a confirmed order, so its customer cannot change. "
            "Unconfirm the order first.",
        )
    if customer_id:
        customer = Customer.objects.filter(id=customer_id).first()
        if not customer:
            raise not_found("Customer")
        enquiry.customer = customer

    for key, value in updates.items():
        if key not in ENQUIRY_EDITABLE:
            continue  # nothing else is the edit form's to change
        setattr(enquiry, key, value)

    enquiry.updated_by_user_id = actor_user_id
    enquiry.save()
    return enquiry


@tenant_atomic
def delete_enquiry(*, enquiry_id: uuid.UUID) -> None:
    """Delete an enquiry, enforcing dependency protections."""
    enquiry = Enquiry.objects.filter(id=enquiry_id).first()
    if not enquiry:
        raise not_found("Enquiry")

    if enquiry.status == EnquiryStatus.CONFIRMED:
        raise ConflictError(
            code="is_confirmed",
            message=(
                "Cannot delete a confirmed order. "
                "Unconfirm it first if there are no service records."
            ),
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

    site = ConfirmedSite.objects.filter(enquiry=enquiry).first()
    if site:
        has_reports = site.service_reports.exists()
        has_water = site.water_reports.exists()
        has_complaints = site.complaints.exists()
        has_orders = site.ecommerce_orders.exists()
        # The order's AMCs are its enquiry's (one-to-one; 2026-11-27).
        has_confirmed_amc = Quotation.objects.filter(
            enquiry_id=site.enquiry_id,
            quote_type=QuoteType.AMC,
            status=QuotationStatus.CONFIRMED,
        ).exists()

        if has_reports or has_water or has_complaints or has_orders or has_confirmed_amc:
            raise ConflictError(
                code="has_field_records",
                message=(
                    "Cannot delete this enquiry because its site has service reports, "
                    "water reports, complaints, or store orders. "
                    "These are legal customer records that must be preserved."
                ),
            )
    # Quotes first: they PROTECT their enquiry and their order (2026-11-27).
    Quotation.objects.filter(enquiry=enquiry).delete()
    if site:
        # Safe to delete site because it has no field records
        site.delete()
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


#: Quote types raised on an open enquiry (a sale not yet won).
ENQUIRY_QUOTE_TYPES = (QuoteType.STANDARD,)


def _quote_site(
    *,
    enquiry: Enquiry,
    quote_type: str,
    site_id: uuid.UUID | None,
    existing: Quotation | None,
) -> ConfirmedSite | None:
    """
    WHAT A QUOTE IS FOR decides what it references, and the server decides it.

    - A STANDARD quote is raised on an OPEN enquiry:
      it references the enquiry only, never a site, and a confirmed enquiry
      takes no new one (the customer has already ordered; a new sale is a new
      enquiry).
    - An AMC quote is raised EITHER on a confirmed order (an OC) -- the
      enquiry's own order -- OR on an OPEN enquiry for a site we have not sold
      (no order yet). Confirming the second kind is not set up yet: see
      confirm_amc_quote.
    - Once saved, a quote's type is fixed, and so is its enquiry.

    Returns the ORDER the quote is for (None for an enquiry quote). Nothing is
    stored from it but `reference_type` and `reference_no` (2026-11-27,
    `0025`): the quote's only link is its enquiry, whose order this is.
    """
    if quote_type not in QuoteType.values:
        raise InvalidInputError(message="Unknown quote type.", quote_type=quote_type)

    if existing is not None:
        if quote_type != existing.quote_type:
            raise InvalidInputError(
                message="The type of a saved quote cannot be changed. Create a new quote instead.",
                quote_id=str(existing.id),
            )
        order = existing.order
        if site_id and order is not None and str(site_id) != str(order.id):
            raise InvalidInputError(
                message="A saved quote cannot be moved to another order.",
                quote_id=str(existing.id),
            )
        if order is not None or quote_type != QuoteType.AMC:
            return order
        # An AMC saved on its enquiry before the order existed: on its order now.

    if quote_type in ENQUIRY_QUOTE_TYPES:
        if site_id:
            raise InvalidInputError(
                message="A standard quote is raised on an enquiry, not on an order.",
            )
        if existing is None and enquiry.status == EnquiryStatus.CONFIRMED:
            raise ConflictError(
                code="enquiry_confirmed",
                message="This enquiry is already confirmed. Raise a new enquiry for a new sale.",
            )
        return None

    # AMC on a confirmed order: the enquiry's own active site with an OC number.
    site = (
        ConfirmedSite.objects.filter(enquiry=enquiry, is_active=True)
        .exclude(oc_number="")
        .first()
    )
    if site_id and (site is None or str(site_id) != str(site.id)):
        raise InvalidInputError(
            message="The selected site does not belong to this enquiry.",
            site_id=str(site_id),
        )
    if site is not None:
        # A confirmed customer's AMC always references their site --- and while
        # that site has a confirmed AMC, a new AMC quote has no purpose.
        _refuse_if_amc_active(site=site, enquiry=enquiry)
        return site
    if enquiry.status == EnquiryStatus.CONFIRMED:
        raise ConflictError(
            code="no_confirmed_site",
            message="This enquiry is confirmed but has no active site with an OC number.",
        )
    # AMC on an open enquiry: no site yet.
    return None


def _active_amc(*, site: ConfirmedSite | None, enquiry: Enquiry) -> Quotation | None:
    """
    The confirmed AMC covering this enquiry and its order. An order is
    one-to-one with its enquiry, so the enquiry's AMCs are the order's.
    """
    return Quotation.objects.filter(
        enquiry=enquiry, quote_type=QuoteType.AMC, status=QuotationStatus.CONFIRMED
    ).first()


def _refuse_if_amc_active(*, site: ConfirmedSite | None, enquiry: Enquiry, except_id=None) -> None:
    active = _active_amc(site=site, enquiry=enquiry)
    if active is not None and active.id != except_id:
        raise ConflictError(
            code="amc_active",
            message=f"This site already has a confirmed AMC ({active.quote_no}). "
            "Unconfirm it first to quote or confirm another.",
        )


def _line_unit(item: dict) -> str:
    """A quote line's unit: the one typed on the line, else its item's, else none."""
    if item.get("unit"):
        return str(item["unit"])[:20]
    product_id = item.get("product_id")
    if product_id:
        product = ProductCatalog.objects.filter(id=product_id).only("unit").first()
        if product:
            return product.unit
    return ""


def _reference_type_for(site: ConfirmedSite | None) -> str:
    """ORDER_CONFIRMATION for a quote on an order (its site), else ENQUIRY."""
    return QuoteReferenceType.ORDER_CONFIRMATION if site else QuoteReferenceType.ENQUIRY


def _reference_for(*, enquiry: Enquiry, site: ConfirmedSite | None) -> str | None:
    """
    WHAT A QUOTE IS FOR, as a number (the owner, 2026-11-26): the confirmed
    order's OC number for an AMC raised on it, otherwise the enquiry's number.
    Stored on the quote (`Quotation.reference_no`); None where there is none.
    """
    if site is not None and site.oc_number:
        return site.oc_number
    return enquiry.enquiry_no or None


@tenant_atomic
def save_quotation(
    *,
    enquiry_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    quote_data: dict,
    existing_quote_id: uuid.UUID | None = None,
) -> Enquiry:
    enquiry = Enquiry.objects.filter(id=enquiry_id).first()
    if not enquiry:
        raise not_found("Enquiry")

    from_details = quote_data.pop("from_details")
    to_details = quote_data.pop("to_details")
    items_data = quote_data.pop("items")

    # THE CUSTOMER IS THE ENQUIRY'S. A quote cannot be addressed to somebody
    # else by editing a text box; to change the customer, change the enquiry.
    to_details["company_name"] = enquiry.customer.name

    # Resolve sender company name and details if missing or empty
    if not from_details.get("company_name"):
        from core.organizations.models import Territory
        # The sender is the territory the quote's enquiry lives at -- the root
        # (the head office) shows the organisation's name (`display_name`).
        effective_unit_id = enquiry.territory_id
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
        existing = Quotation.objects.filter(id=existing_quote_id, enquiry=enquiry).first()
        if not existing:
            raise not_found("Quotation")
    site = _quote_site(
        enquiry=enquiry,
        quote_type=quote_data.get("type"),
        site_id=quote_data.pop("site_id", None),
        existing=existing,
    )

    # THE QUOTE NUMBER IS THE SERVER'S. A saved quote keeps its number; a new one
    # gets the next in sequence. A typed or client-made number is never used.
    quote_data.pop("quote_no", None)

    if existing is not None:
        quote = existing
        quote.reference_type = _reference_type_for(site)
        quote.reference_no = _reference_for(enquiry=enquiry, site=site)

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
                quote.commission_status = "PAYABLE" if quote.status == "CONFIRMED" else "PENDING"
        elif quote.commission_status != "PAID":
            quote.commission_status = "NONE"

        quote.updated_by_user_id = actor_user_id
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
        comm_status = "NONE"
        if comm_amount and float(comm_amount) > 0:
            comm_status = "PAYABLE" if quote_data.get("status") == "CONFIRMED" else "PENDING"

        quote = Quotation(
            # The quote lives where its enquiry lives (`home_follows`), so it is
            # numbered in the enquiry's territory's sequence.
            quote_no=_generate_quote_number(enquiry.territory_id, quote_data["type"]),
            enquiry=enquiry,
            created_by_user_id=actor_user_id,
            bank_account_id=quote_data.pop("selected_bank_id"),
            quote_type=quote_data.pop("type"),
            reference_type=_reference_type_for(site),
            reference_no=_reference_for(enquiry=enquiry, site=site),
            commission_status=comm_status,
            **quote_data,
        )
        for key, value in from_details.items():
            setattr(quote, f"from_{key}", value)
        for key, value in to_details.items():
            setattr(quote, f"to_{key}", value)
        quote.save()

    for item in items_data:
        item["base_price"] = _locked_base_price(item, previous_prices)
        QuotationItem.objects.create(
            quotation=quote,
            product_id=item.get("product_id"),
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

    return enquiry


#: Statuses of a visit that has not happened yet (site_services' ScheduleStatus;
#: spelled out because sales may not import that module).
_UPCOMING_VISIT_STATUSES = ("SCHEDULED", "IN_PROGRESS")


def _quotation_dependencies(enquiry: Enquiry, quote: Quotation) -> dict:
    # Read through the reverse relation: counting needs no import of site_services.
    visits = quote.service_schedules.all()
    upcoming = visits.filter(status__in=_UPCOMING_VISIT_STATUSES).count()
    visits = {"upcoming_visits": upcoming, "past_visits": visits.count() - upcoming}
    deps = {
        "quote_type": quote.quote_type,
        "is_confirmed": quote.status == QuotationStatus.CONFIRMED,
        "upcoming_visits": visits["upcoming_visits"],
        "past_visits": visits["past_visits"],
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
    # A confirmed machine sale is the order itself; it has its own unconfirm step.
    elif (
        quote.quote_type != QuoteType.AMC
        and quote.status == QuotationStatus.CONFIRMED
        and enquiry.status == EnquiryStatus.CONFIRMED
    ):
        deps["blocked_reason"] = (
            "This quotation is the confirmed order. Unconfirm the order before deleting it."
        )

    deps["has_dependents"] = bool(
        deps["is_confirmed"]
        or deps["upcoming_visits"]
        or deps["past_visits"]
        or deps["techno_commercial_documents"]
    )
    return deps


def quotation_dependencies(*, enquiry_id: uuid.UUID, quote_id: uuid.UUID) -> dict:
    """What deleting this quotation would affect --- shown before the user confirms."""
    enquiry = Enquiry.objects.filter(id=enquiry_id).first()
    if not enquiry:
        raise not_found("Enquiry")
    quote = Quotation.objects.filter(id=quote_id, enquiry=enquiry).first()
    if not quote:
        raise not_found("Quotation")
    return _quotation_dependencies(enquiry, quote)


@tenant_atomic
def delete_quotation(
    *,
    enquiry_id: uuid.UUID,
    quote_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    confirmed: bool = False,
) -> Enquiry:
    """
    Delete a quotation, after `quotation_dependencies` has been shown to the user.

    Refused outright (`delete_blocked`) when a dependency cannot be undone or
    must be handled first; refused with `has_dependents` when there are
    dependents the user has not confirmed. On delete, an AMC's upcoming visits
    are cancelled; its past visits and any techno-commercial documents are kept,
    just unlinked.
    """
    enquiry = Enquiry.objects.filter(id=enquiry_id).first()
    if not enquiry:
        raise not_found("Enquiry")

    quote = Quotation.objects.filter(id=quote_id, enquiry=enquiry).first()
    if not quote:
        raise not_found("Quotation")

    deps = _quotation_dependencies(enquiry, quote)
    if deps["blocked_reason"]:
        raise ConflictError(code="delete_blocked", message=deps["blocked_reason"])
    if deps["has_dependents"] and not confirmed:
        raise ConflictError(
            code="has_dependents",
            message="This quotation has linked records. Review them and confirm to delete.",
        )

    # An AMC's upcoming visits are cancelled by site_services, which owns them:
    # its handler listens for this delete (pre_delete on dms_sales.Quotation).
    quote.delete()

    # A won enquiry with no order quote left is open again (deleting the order
    # quote itself is refused above; this keeps the rule true whatever happens).
    if enquiry.status == EnquiryStatus.CONFIRMED and _order_quote(enquiry) is None:
        enquiry.status = EnquiryStatus.PENDING
        enquiry.updated_by_user_id = actor_user_id
        enquiry.save(update_fields=["status", "updated_by_user_id"])

    return enquiry


#: Indian financial year runs April to March; OC numbers restart each year.
_FY_ZONE = ZoneInfo("Asia/Kolkata")


def _financial_year_label(today: datetime.date) -> str:
    """26-27 for any date from 1 Apr 2026 to 31 Mar 2027."""
    start = today.year if today.month >= 4 else today.year - 1
    return f"{start % 100:02d}-{(start + 1) % 100:02d}"


# ---------------------------------------------------------------------------
# NUMBERS: <PREFIX>/<territory code>/<FY>/<NNNN> (the owner, 2026-11-26)
#
#   ENQ/DLM/26-27/0001   QT/DLM/26-27/0001   SPR/...   OC/DLM/26-27/0001
#
# AMC QUOTES ARE QT/ TOO (the owner, 2026-11-26): one quote series shared with
# machine quotes (was AMC/...). The Type says which; nothing reads the prefix.
#
# Each territory counts its own 1, 2, 3 per prefix and financial year, and the
# CODE makes every number unique in the organisation: Delete territory moves
# records across territories and they keep their numbers without colliding.
# Replaces `main`'s per-dealership `ENQ/26-27/0001` (PR #36) and the older
# `STP/OC/26-27/001`.
# ---------------------------------------------------------------------------


def _territory_code(territory_id: uuid.UUID) -> str:
    """The code of the territory a record is filed at (control database)."""
    from core.organizations.models import Territory

    territory = (
        Territory.objects.using("default").select_related("organization").get(pk=territory_id)
    )
    if not territory.code:
        raise TerritoryNeedsACodeError(territory.display_name)
    return territory.code


def _next_number(
    model, field: str, prefix: str, territory_id: uuid.UUID, also: tuple = ()
) -> str:
    """
    The next `<prefix>/<code>/<FY>/NNNN` for a record filed at `territory_id`.

    Runs inside the creating transaction and locks the territory's rows of
    `model` first, so two records saved at once queue up instead of reading
    the same last number.

    COUNTED BY THE NUMBER'S OWN PREFIX ACROSS THE WHOLE ORGANISATION (this
    tenant database), not by the territory's rows: a record moved in from
    elsewhere keeps its number, and a code once used by another territory can
    never be handed out twice. `all_territories`, never `objects`: the scoped
    manager would hide rows the caller may not see. The unique constraint on
    the number is the backstop.

    `also` names further (model, field) pairs that draw on the SAME series:
    OC numbers live on confirmed orders (`ConfirmedSite`) and on confirmed
    quotes (`Quotation.oc_number`, AMC contracts), and must never repeat.
    """
    fy = _financial_year_label(timezone.now().astimezone(_FY_ZONE).date())
    head = f"{prefix}/{_territory_code(territory_id)}/{fy}/"
    # Evaluated for the lock it takes, not for the rows.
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


def _generate_sequential_oc_number(territory_id: uuid.UUID) -> str:
    """
    OC/DLM/26-27/0001 -- an order confirmation's number ("STP/" dropped, the
    owner). ONE series for a confirmed machine order and a confirmed AMC (the
    owner, 2026-11-26): counted across both places such numbers are kept.
    """
    return _next_number(
        ConfirmedSite, "oc_number", "OC", territory_id, also=((Quotation, "oc_number"),)
    )


@tenant_atomic
def confirm_order(
    *,
    enquiry_id: uuid.UUID,
    quote_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> Enquiry:
    enquiry = Enquiry.objects.filter(id=enquiry_id).first()
    if not enquiry:
        raise not_found("Enquiry")

    if enquiry.status == EnquiryStatus.CONFIRMED:
        raise ConflictError(code="already_confirmed", message="Enquiry is already confirmed.")

    quote = Quotation.objects.filter(id=quote_id, enquiry=enquiry).first()
    if not quote:
        raise not_found("Quotation")
    if quote.quote_type == QuoteType.AMC:
        raise ConflictError(
            code="amc_not_an_order",
            message="An AMC quote cannot confirm the order. Confirm the machine quote instead.",
        )

    # THE ORDER BELONGS TO THE ENQUIRY'S UNIT, not to whoever clicks Confirm.
    # An organisation admin confirming a dealer's enquiry must produce that
    # dealer's site and that dealer's OC number, not the head office's.
    territory_id = enquiry.territory_id

    # Reuse the OC number if this enquiry was confirmed before: its site keeps it.
    existing_site = ConfirmedSite.objects.filter(enquiry=enquiry).first()
    if existing_site and existing_site.oc_number:
        oc_number = existing_site.oc_number
    else:
        oc_number = _generate_sequential_oc_number(territory_id)

    # Which quote won is the quote's own status (set below), not a copy here.
    enquiry.status = EnquiryStatus.CONFIRMED
    enquiry.updated_by_user_id = actor_user_id
    enquiry.save(update_fields=["status", "updated_by_user_id"])

    quote.status = QuotationStatus.CONFIRMED
    # The order's OC number is shown on its confirmed quote too (2026-11-26).
    quote.oc_number = oc_number
    if (
        quote.commission_amount
        and float(quote.commission_amount) > 0
        and quote.commission_status != "PAID"
    ):
        quote.commission_status = "PAYABLE"
        quote.save(update_fields=["status", "oc_number", "commission_status"])
    else:
        quote.save(update_fields=["status", "oc_number"])

    # The order links only its enquiry (2026-11-27, `0026`): its customer and
    # winning quote are read through it. Its installation address starts as the
    # customer's address and is the order's own from then on (Site Services can
    # change it), so confirming again only fills it where it is empty.
    customer = enquiry.customer

    # Create or reactivate the 1:1 ConfirmedSite pivot (never duplicate)
    if existing_site:
        existing_site.is_active = True
        existing_site.oc_number = oc_number
        if not existing_site.address:
            existing_site.address = customer.address
        if not existing_site.pincode:
            existing_site.pincode = customer.pincode
        existing_site.save(update_fields=["is_active", "oc_number", "address", "pincode"])
    else:
        ConfirmedSite.objects.create(
            territory_id=territory_id,
            enquiry=enquiry,
            oc_number=oc_number,
            address=customer.address,
            pincode=customer.pincode,
            created_by_user_id=actor_user_id,
        )

    return enquiry


@tenant_atomic
def unconfirm_order(
    *,
    enquiry_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> Enquiry:
    enquiry = Enquiry.objects.filter(id=enquiry_id).first()
    if not enquiry:
        raise not_found("Enquiry")

    if enquiry.status != EnquiryStatus.CONFIRMED:
        raise ConflictError(code="not_confirmed", message="Enquiry is not currently confirmed.")

    site = ConfirmedSite.objects.filter(enquiry=enquiry).first()
    if site:
        # Check for dependent field records that must be preserved
        has_reports = site.service_reports.exists()
        has_water = site.water_reports.exists()
        has_complaints = site.complaints.exists()
        has_orders = site.ecommerce_orders.exists()
        # The order's AMCs are its enquiry's (one-to-one; 2026-11-27).
        has_confirmed_amc = Quotation.objects.filter(
            enquiry_id=site.enquiry_id,
            quote_type=QuoteType.AMC,
            status=QuotationStatus.CONFIRMED,
        ).exists()

        if has_reports or has_water or has_complaints or has_orders or has_confirmed_amc:
            reasons = []
            if has_reports:
                reasons.append("service reports")
            if has_water:
                reasons.append("water reports")
            if has_complaints:
                reasons.append("complaints")
            if has_orders:
                reasons.append("store orders")
            if has_confirmed_amc:
                reasons.append("confirmed AMC contracts")
            joined_reasons = ", ".join(reasons)
            raise ConflictError(
                code="has_field_records",
                message=(
                    f"Cannot unconfirm this order because the site has {joined_reasons} on record. "
                    "These are legal customer records that must be preserved."
                ),
            )

        # Deactivate all sites associated with this enquiry
        ConfirmedSite.objects.filter(enquiry=enquiry).update(is_active=False)

    # Revert the confirmed quotation status if attached
    quote = _order_quote(enquiry)
    if quote:
        if quote.commission_status == "PAID" or quote.total_commission_paid > 0:
            raise ConflictError(
                code="commission_paid",
                message=(
                    "Cannot unconfirm this order because commission has already been paid out."
                ),
            )
        quote.status = QuotationStatus.QUOTE_SENT
        # The OC number belongs to the order (its site keeps it): it goes
        # to whichever quote confirms the order next.
        quote.oc_number = None
        if quote.commission_status == "PAYABLE":
            quote.commission_status = "PENDING"
        quote.save(update_fields=["status", "oc_number", "commission_status"])

    enquiry.status = EnquiryStatus.PENDING
    enquiry.updated_by_user_id = actor_user_id
    enquiry.save(update_fields=["status", "updated_by_user_id"])

    return enquiry


@tenant_atomic
def confirm_amc_quote(
    *,
    enquiry_id: uuid.UUID,
    quote_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> Enquiry:
    enquiry = Enquiry.objects.filter(id=enquiry_id).first()
    if not enquiry:
        raise not_found("Enquiry")

    quote = Quotation.objects.filter(id=quote_id, enquiry=enquiry).first()
    if not quote:
        raise not_found("Quotation")

    if quote.quote_type != QuoteType.AMC:
        raise ConflictError(
            code="not_amc",
            message="Only AMC quotes can be confirmed via this endpoint.",
        )

    if quote.status == QuotationStatus.CONFIRMED:
        raise ConflictError(code="already_confirmed", message="Quotation is already confirmed.")

    order = (
        ConfirmedSite.objects.filter(enquiry=enquiry, is_active=True).exclude(oc_number="").first()
    )
    _refuse_if_amc_active(site=order, enquiry=enquiry, except_id=quote.id)

    if order is None:
        # An AMC raised on an open enquiry: there is no site for it to cover
        # yet. How that site is created on confirmation is still to be decided,
        # so it is refused rather than confirmed onto nothing.
        raise ConflictError(
            code="amc_without_site",
            message="This AMC quote is for an enquiry with no confirmed site yet. "
            "Confirming it (and creating the site) is not set up yet.",
        )

    quote.status = QuotationStatus.CONFIRMED
    # A CONFIRMED AMC IS AN ORDER OF ITS OWN (the owner, 2026-11-26): it gets
    # the next number of the SAME OC series as machine orders, filed in its
    # enquiry's territory. Confirming it again after an unconfirm keeps it.
    if not quote.oc_number:
        quote.oc_number = _generate_sequential_oc_number(enquiry.territory_id)
    # An AMC saved on the enquiry before the order existed is on the order now.
    quote.reference_type = QuoteReferenceType.ORDER_CONFIRMATION
    quote.reference_no = _reference_for(enquiry=enquiry, site=order)
    quote.save(update_fields=["status", "oc_number", "reference_type", "reference_no"])

    return enquiry



#: Visit statuses that mean the service was (being) carried out.
_DELIVERED_VISIT_STATUSES = ("IN_PROGRESS", "COMPLETED")


@tenant_atomic
def unconfirm_amc_quote(
    *,
    enquiry_id: uuid.UUID,
    quote_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    confirmed: bool = False,
) -> Enquiry:
    """
    Take a confirmed AMC back to "quote sent", like unconfirming a sales order,
    so another AMC quote for the site can be confirmed instead.

    - REFUSED once service has been carried out under it (a visit in progress
      or completed): that work happened under this contract.
    - Its upcoming (scheduled) visits are cancelled, with the reason recorded
      on each visit. The caller is told how many first and must confirm.
    """
    enquiry = Enquiry.objects.filter(id=enquiry_id).first()
    if not enquiry:
        raise not_found("Enquiry")
    quote = (
        Quotation.objects.select_for_update()
        .filter(id=quote_id, enquiry=enquiry, quote_type=QuoteType.AMC)
        .first()
    )
    if not quote:
        raise not_found("Quotation")
    if quote.status != QuotationStatus.CONFIRMED:
        raise ConflictError(code="not_confirmed", message="This AMC quote is not confirmed.")

    # Read through the reverse relation: counting needs no import of site_services.
    visits = quote.service_schedules.all()
    delivered = visits.filter(status__in=_DELIVERED_VISIT_STATUSES).count()
    if delivered:
        raise ConflictError(
            code="amc_has_service",
            message=f"{delivered} visit(s) under this AMC have already been carried out, "
            "so it cannot be unconfirmed.",
        )
    upcoming = visits.filter(status="SCHEDULED").count()
    if upcoming and not confirmed:
        raise ConflictError(
            code="has_dependents",
            message=f"{upcoming} scheduled visit(s) under this AMC will be cancelled.",
        )

    quote.status = QuotationStatus.QUOTE_SENT
    quote.updated_by_user_id = actor_user_id
    quote.save(update_fields=["status", "updated_by_user_id", "updated_at"])
    amc_quote_unconfirmed.send(sender=Quotation, quote_id=quote.id, actor_user_id=actor_user_id)
    return enquiry

# ============================================================================
# Master Data (Bank Accounts & Products)
# ============================================================================


@tenant_atomic
def create_bank_account(
    *,
    territory_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    bank_name: str,
    account_no: str,
    ifsc_code: str,
    branch_name: str = "",
    is_default: bool = False,
    is_active: bool = True,
) -> BankAccount:
    if is_default:
        if territory_id is None:
            BankAccount.all_territories.filter(territory_id__isnull=True, is_default=True).update(
                is_default=False
            )
        else:
            BankAccount.all_territories.filter(
                territory_id=territory_id, is_default=True
            ).update(is_default=False)

    bank = BankAccount.objects.create(
        territory_id=territory_id,
        created_by_user_id=actor_user_id,
        bank_name=bank_name,
        account_no=account_no,
        ifsc_code=ifsc_code,
        branch_name=branch_name,
        is_default=is_default,
        is_active=is_active,
    )
    return bank


@tenant_atomic
def update_bank_account(
    *,
    bank_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    request_unit_id: uuid.UUID | None = None,
    is_org_admin: bool = False,
    **updates,
) -> BankAccount:
    bank = BankAccount.all_territories.filter(id=bank_id).first()
    if not bank:
        raise not_found("Bank Account")

    # Protection: Dealers cannot modify Org banks
    if bank.territory_id is None and not is_org_admin:
        from rest_framework.exceptions import PermissionDenied

        raise PermissionDenied("Dealers cannot modify organization bank accounts.")

    # Protection: Dealers cannot modify other dealers' banks
    if (
        bank.territory_id is not None
        and not is_org_admin
        and str(bank.territory_id) != str(request_unit_id)
    ):
        from rest_framework.exceptions import PermissionDenied

        raise PermissionDenied(
            "You do not have permission to modify this dealership's bank accounts."
        )

    if updates.get("is_default"):
        if bank.territory_id is None:
            BankAccount.all_territories.filter(territory_id__isnull=True, is_default=True).exclude(
                id=bank_id
            ).update(is_default=False)
        else:
            BankAccount.all_territories.filter(
                territory_id=bank.territory_id, is_default=True
            ).exclude(id=bank_id).update(is_default=False)

    for key, value in updates.items():
        setattr(bank, key, value)

    bank.updated_by_user_id = actor_user_id
    bank.save()
    return bank


@tenant_atomic
def delete_bank_account(
    *,
    bank_id: uuid.UUID,
    request_unit_id: uuid.UUID | None = None,
    is_org_admin: bool = False,
) -> None:
    bank = BankAccount.all_territories.filter(id=bank_id).first()
    if not bank:
        raise not_found("Bank Account")

    if bank.territory_id is None and not is_org_admin:
        from rest_framework.exceptions import PermissionDenied

        raise PermissionDenied("Dealers cannot delete organization bank accounts.")

    if (
        bank.territory_id is not None
        and not is_org_admin
        and str(bank.territory_id) != str(request_unit_id)
    ):
        from rest_framework.exceptions import PermissionDenied

        raise PermissionDenied(
            "You do not have permission to delete this dealership's bank accounts."
        )

    bank.delete()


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


@tenant_atomic
def create_item(
    *,
    territory_id: uuid.UUID | None,
    actor_user_id: uuid.UUID,
    image=None,
    **fields,
) -> ProductCatalog:
    """
    New Item. Filed at `territory_id`: None for the organisation (company-wide,
    Public: Read), else the creator's territory (Private).
    """
    cleaned = _clean_item_fields(fields)
    if not cleaned.get("name"):
        raise InvalidInputError(message="An item needs a name.")
    item = ProductCatalog(territory_id=territory_id, created_by_user_id=actor_user_id, **cleaned)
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
    **fields,
) -> ProductCatalog:
    """Edit Item. An item the person cannot see is 404; one they may only read, 403."""
    item = ProductCatalog.objects.filter(id=item_id).first()
    if not item:
        raise not_found("Item")
    _assert_may_change_item(item, organisation_level=organisation_level)
    cleaned = _clean_item_fields(fields)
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


@tenant_atomic
def create_techno_commercial_document(
    *,
    territory_id: uuid.UUID,
    created_by_user_id: uuid.UUID,
    file,
    title: str,
    notes: str = "",
    site_id: uuid.UUID | str | None = None,
    site_name: str = "",
    quotation_id: uuid.UUID | str | None = None,
    quote_number: str = "",
) -> TechnoCommercialDocument:
    file_name = getattr(file, "name", "document")
    file_size_bytes = getattr(file, "size", 0)
    file_size = _format_file_size(file_size_bytes)
    mime_type = getattr(file, "content_type", "")

    site = None
    if site_id:
        site = ConfirmedSite.objects.filter(id=site_id).first()
        if site and not site_name:
            site_name = site.site_name or (site.customer.name if site.customer else "")

    quotation = None
    if quotation_id:
        quotation = Quotation.objects.filter(id=quotation_id).first()
        if quotation and not quote_number:
            quote_number = quotation.quote_number

    doc = TechnoCommercialDocument.objects.create(
        territory_id=territory_id,
        created_by_user_id=created_by_user_id,
        file=file,
        title=title,
        file_name=file_name,
        file_size=file_size,
        mime_type=mime_type,
        notes=notes,
        site=site,
        site_name=site_name,
        quotation=quotation,
        quote_number=quote_number,
    )
    return doc


@tenant_atomic
def update_techno_commercial_document(
    *,
    document_id: uuid.UUID | str,
    actor_user_id: uuid.UUID,
    is_manager_or_admin: bool = True,
    **updates,
) -> TechnoCommercialDocument:
    doc = TechnoCommercialDocument.objects.filter(id=document_id).first()
    if not doc:
        raise not_found("TechnoCommercialDocument")

    file = updates.pop("file", None)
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

    if "site_id" in updates:
        s_id = updates.pop("site_id")
        if s_id:
            doc.site = ConfirmedSite.objects.filter(id=s_id).first()
            if doc.site and not updates.get("site_name"):
                doc.site_name = doc.site.site_name or (
                    doc.site.customer.name if doc.site.customer else ""
                )
        else:
            doc.site = None

    if "quotation_id" in updates:
        q_id = updates.pop("quotation_id")
        if q_id:
            doc.quotation = Quotation.objects.filter(id=q_id).first()
            if doc.quotation and not updates.get("quote_number"):
                doc.quote_number = doc.quotation.quote_number
        else:
            doc.quotation = None

    for key, value in updates.items():
        if hasattr(doc, key):
            setattr(doc, key, value)

    doc.updated_by_user_id = actor_user_id
    doc.save()
    return doc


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

    # Seen when its enquiry is (C72 piece 4): `Quotation.objects` is the
    # territory wall only, so the people test comes from the enquiry.
    quote = Quotation.objects.filter(
        id=quote_id, enquiry__in=Enquiry.objects.values("pk")
    ).first()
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

    if amount is not None:
        installment_amount = Decimal(str(amount))
    else:
        installment_amount = remaining_balance

    if installment_amount > remaining_balance:
        installment_amount = remaining_balance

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
        installment_amount = Decimal(str(amount))
    else:
        installment_amount = remaining_balance

    if installment_amount > remaining_balance:
        installment_amount = remaining_balance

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
