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

from config.transactions import tenant_atomic
from products.accounts.models import AgentPayout
from products.dms.sales.models import (
    Enquiry,
    EnquiryStatus,
    Followup,
    Quotation,
    QuotationItem,
    QuotationStatus,
    TechnoCommercialDocument,
)
from products.dms.sales.selectors import visible_quotes_q
from products.shared.dates import quote_today
from products.shared.models import (
    WON_ORDER_STATUSES,
    ConfirmedSite,
    Contact,
    Customer,
    QuoteType,
    SalesDocument,
    SalesOrder,
    SalesOrderStatus,
    SalesStatusChange,
)
from products.shared.numbering import next_number
from products.shared.owners import OWNER_FIELD, set_owner
from products.shared.selectors.sales_orders import live_order
from products.shared.services.amc_types import NO_AMC_TYPE, amc_type_fields
from products.shared.services.banks import bank_for_record
from products.shared.services.customers import get_contact, get_customer, get_or_create_customer
from products.shared.services.history import move_status, record_change
from products.shared.services.items import (
    assert_lines_fit,
    line_item_name,
    line_unit,
    locked_base_price,
)
from shared.base_models import whole_deal
from shared.exceptions import ConflictError, InvalidInputError, not_found

logger = logging.getLogger(__name__)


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
    contact = get_contact(contact_id)

    if customer_id:
        # Any customer the person may see (2026-11-27): their territory and
        # everything below it. The manager applies that wall, so another
        # dealership's customer is "not found", as on every other record. The
        # customer may sit elsewhere in the person's area than the enquiry.
        customer = Customer.objects.filter(id=customer_id).first()
        if not customer:
            raise not_found("Customer")
    elif clean_name:
        customer = get_or_create_customer(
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
    record_change(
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
        customer = get_customer(customer_id)
        if customer != enquiry.customer:
            enquiry.customer = customer
            # A contact person of the old customer is not one of the new one's.
            if not contact_given and enquiry.contact and enquiry.contact.customer_id != customer.id:
                enquiry.contact = None
    if contact_given:
        enquiry.contact = get_contact(contact_id)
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
    enquiry = locked_enquiry(enquiry_id)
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
            locked_quote(enquiry_id, existing_quote_id)[1]
            if existing_quote_id
            else locked_enquiry(enquiry_id)
        )
        customer, contact = enquiry.customer, enquiry.contact
        reference_no = enquiry.enquiry_no or None
    else:
        enquiry = None
        customer = get_customer(customer_id)
        if customer is None:
            raise InvalidInputError(message="Choose the customer this quote is for.")
        contact = get_contact(contact_id)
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
        existing, _ = locked_quote(enquiry_id, existing_quote_id)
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
        if live_order(quote=existing) is not None:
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
        assert_enquiry_not_closed(enquiry)

    # R4: the account it prints is one of its own territory's.
    bank_for_record(
        quote_data.get("selected_bank_id"),
        home_territory_id,
        field="selected_bank_id",
        kept_id=existing.bank_account_id if existing is not None else None,
    )

    quote_data.update(
        amc_type_fields(amc_type_id, home_territory_id, current=existing)
        if quote_type == QuoteType.AMC
        else NO_AMC_TYPE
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
        record_change(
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
        item["base_price"] = locked_base_price(item, previous_prices)
        QuotationItem.objects.create(
            quotation=quote,
            product_id=item.get("product_id"),
            item_name=line_item_name(item, index),
            description=item.get("description", ""),
            hsn_code=item.get("hsn", ""),
            # The item's unit as the line was written (Items, 2026-11-27).
            unit=line_unit(item),
            locked_base_price=item.get("base_price", 0),
            locked_margin=item.get("margin", 0),
            locked_gst_rate=item.get("gst_rate", 18),
            quantity=item.get("quantity", 1),
            created_by_user_id=actor_user_id,
        )

    # "Save and Send" sends the draft -- and its validity starts (2026-11-30).
    if requested == QuotationStatus.SENT and quote.status == QuotationStatus.DRAFT:
        _stamp_validity(quote)
        move_status(quote, QuotationStatus.SENT, actor_user_id=actor_user_id)
    sync_enquiry_status(enquiry, actor_user_id=actor_user_id)
    return quote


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
    quote, enquiry = locked_quote(enquiry_id, quote_id)

    deps = _quotation_dependencies(enquiry, quote)
    if deps["blocked_reason"]:
        raise ConflictError(code="delete_blocked", message=deps["blocked_reason"])
    if deps["has_dependents"] and not confirmed:
        raise ConflictError(
            code="has_dependents",
            message="This quotation has linked records. Review them and confirm to delete.",
        )

    record_change(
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
    record_change(
        enquiry=previous.enquiry,
        customer=previous.customer,
        document=SalesDocument.QUOTATION,
        document_id=previous.id,
        from_status=QuotationStatus.REVISED,
        to_status=was,
        actor_user_id=actor_user_id,
        reason=f"Its revision {deleted.quote_no} was deleted.",
    )


def _generate_enquiry_number(territory_id: uuid.UUID) -> str:
    """ENQ/DLM/26-27/0001, ... -- the enquiry's own number, never changed."""
    return next_number(Enquiry, "enquiry_no", "ENQ", territory_id)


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
    return next_number(
        Quotation, "quote_no", QUOTE_NUMBER_PREFIX.get(quote_type, "QT"), territory_id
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
        record_change(
            enquiry=enquiry,
            document=SalesDocument.ENQUIRY,
            document_id=enquiry.id,
            from_status=was,
            to_status=status,
            actor_user_id=actor_user_id,
        )
    return enquiry


def locked_enquiry(enquiry_id: uuid.UUID) -> Enquiry:
    """
    The enquiry, LOCKED for the rest of the transaction. Every quote and order
    action takes this lock first, so two people acting on one deal queue up:
    "one live order per enquiry" is checked and kept under it.
    """
    enquiry = Enquiry.objects.select_for_update().filter(id=enquiry_id).first()
    if not enquiry:
        raise not_found("Enquiry")
    return enquiry


def locked_quote(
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
        enquiry = locked_deal_enquiry(enquiry_id)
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


def locked_deal_enquiry(enquiry_id: uuid.UUID) -> Enquiry:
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


# ---------------------------------------------------------------------------
# Quote moves
# ---------------------------------------------------------------------------


@tenant_atomic
def reject_quotation(
    *, enquiry_id: uuid.UUID | None, quote_id: uuid.UUID, actor_user_id: uuid.UUID, reason: str = ""
) -> Enquiry | None:
    """The customer turned a sent quote down. The enquiry is Lost once all are."""
    quote, enquiry = locked_quote(enquiry_id, quote_id)
    if live_order(quote=quote) is not None:
        raise ConflictError(
            code="quote_has_order",
            message="This quote has a sales order. Delete the draft order or void it first.",
        )
    move_status(quote, QuotationStatus.REJECTED, actor_user_id=actor_user_id, reason=reason)
    return sync_enquiry_status(enquiry, actor_user_id=actor_user_id)


@tenant_atomic
def reopen_quotation(
    *, enquiry_id: uuid.UUID | None, quote_id: uuid.UUID, actor_user_id: uuid.UUID
) -> Enquiry | None:
    """Mark a rejected quote as sent again -- only while its enquiry is not closed."""
    quote, enquiry = locked_quote(enquiry_id, quote_id)
    assert_enquiry_not_closed(enquiry)
    if quote.status != QuotationStatus.REJECTED:
        raise ConflictError(code="not_rejected", message="Only a rejected quote can be reopened.")
    move_status(quote, QuotationStatus.SENT, actor_user_id=actor_user_id)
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
    quote, enquiry = locked_quote(enquiry_id, quote_id)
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
    assert_enquiry_not_closed(enquiry)
    if live_order(quote=quote) is not None:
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

    move_status(quote, QuotationStatus.REVISED, actor_user_id=actor_user_id, reason=reason)
    record_change(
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


def assert_enquiry_not_closed(enquiry: Enquiry | None) -> None:
    if enquiry is not None and enquiry.status == EnquiryStatus.CLOSED:
        raise ConflictError(
            code="enquiry_closed",
            message="This enquiry is closed: its sales order is confirmed. "
            "Raise a new enquiry for a new sale or an AMC renewal.",
        )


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
    customer = get_customer(customer_id)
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
        customer, quotation = get_customer(customer_id), doc.quotation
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
