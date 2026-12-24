"""
The rules for sales orders: made (from a quotation, or directly), edited, confirmed, voided.

AN ORDER FROM A DMS QUOTATION keeps that quotation and its enquiry in step, through DMS Sales' own
functions -- a module never writes another's records itself. A direct order needs none of it.
"""

from __future__ import annotations

import uuid

from django.utils import timezone

from config.transactions import tenant_atomic
from products.accounts.receivables.selectors import live_invoice
from products.dms.sales.models import Enquiry, Quotation, QuotationStatus
from products.dms.sales.services import (
    assert_enquiry_not_closed,
    locked_deal_enquiry,
    locked_quote,
    sync_enquiry_status,
)
from products.shared.exceptions import InvalidStatusMoveError
from products.shared.models import (
    WON_ORDER_STATUSES,
    ConfirmedSite,
    QuoteType,
    SalesDocument,
    SalesOrder,
    SalesOrderItem,
    SalesOrderStatus,
)
from products.shared.numbering import next_number
from products.shared.owners import OWNER_FIELD, set_owner
from products.shared.selectors.sales_orders import live_order, party_sites, visible_orders_q
from products.shared.services.amc_types import amc_type_fields
from products.shared.services.customers import get_contact, get_customer
from products.shared.services.history import move_status, record_change
from products.shared.services.items import (
    assert_lines_fit,
    line_item_name,
    line_text,
    line_unit,
    locked_base_price,
)
from shared.base_models import whole_deal
from shared.exceptions import ConflictError, InvalidInputError, not_found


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


def _lock_order_deal(order: SalesOrder) -> Enquiry | None:
    """
    Take the lock every order action takes first: its ENQUIRY's -- or, for an
    order with no enquiry (2026-12-02), its QUOTE's. Returns the enquiry, if any.
    """
    if order.enquiry_id is not None:
        # `get_order()` has checked the order is the caller's to see.
        return locked_deal_enquiry(order.enquiry_id)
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
    return next_number(
        SalesOrder, "order_no", "OC", territory_id, also=((ConfirmedSite, "oc_number"),)
    )


def get_order(order_id: uuid.UUID) -> SalesOrder:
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
            item_name=line_item_name(item, index),
            description=item.get("description", ""),
            hsn_code=item.get("hsn", ""),
            unit=line_unit(item),
            locked_base_price=locked_base_price(item, previous),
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
    quote, enquiry = locked_quote(enquiry_id, quote_id)
    assert_enquiry_not_closed(enquiry)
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
    existing = live_order(enquiry=enquiry) if enquiry is not None else live_order(quote=quote)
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
    record_change(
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
    customer = get_customer(customer_id)
    if customer is None:
        raise InvalidInputError(message="Choose the customer this sales order is for.")
    contact = get_contact(contact_id)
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
        values.update(amc_type_fields(fields.get("amc_type_id"), customer.territory_id))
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
    record_change(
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
    order = get_order(order_id)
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
            chosen = amc_type_fields(fields["amc_type_id"], order.territory_id, current=order)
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
    order = get_order(order_id)
    enquiry = _lock_order_deal(order)
    order.refresh_from_db()
    if order.status != SalesOrderStatus.DRAFT:
        raise ConflictError(
            code="order_not_draft",
            message="Only a draft sales order can be deleted. Void a confirmed one instead.",
        )
    record_change(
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
    order = get_order(order_id)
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
    move_status(order, SalesOrderStatus.CONFIRMED, actor_user_id=actor_user_id)
    if quote is None:
        return order
    move_status(quote, QuotationStatus.CONFIRMED, actor_user_id=actor_user_id)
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
    order = get_order(order_id)
    enquiry = _lock_order_deal(order)
    order.refresh_from_db()
    # The order's OWN quote, by the order's key: read whole (step 2).
    quote = _order_quote(order)
    invoice = live_invoice(order)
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
    move_status(order, SalesOrderStatus.VOID, actor_user_id=actor_user_id, reason=reason)
    if quote is None:
        return order
    move_status(
        quote, QuotationStatus.SENT, actor_user_id=actor_user_id, reason="Sales order voided"
    )
    if quote.commission_status == "PAYABLE":
        quote.commission_status = "PENDING"
        quote.save(update_fields=["commission_status"])
    sync_enquiry_status(enquiry, actor_user_id=actor_user_id)
    return order


def order_line_text(line: SalesOrderItem) -> str:
    """What a sales order's line is called wherever its goods go (package, challan)."""
    return line_text(line.product_id, line.item_name, line.description)
