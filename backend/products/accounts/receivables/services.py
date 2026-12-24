"""
MONEY CUSTOMERS OWE US: invoices, payments received, and the agents' commission on them.
"""

from __future__ import annotations

import datetime
import uuid
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

from config.transactions import tenant_atomic
from core.organizations.identifiers import (
    GST_STATES,
    gst_state_code,
    is_valid_gstin,
    is_valid_territory_code,
)
from products.accounts.exceptions import (
    InvalidPaymentAllocationError,
    InvoiceCodeNotThreeError,
    InvoiceHasPaymentsError,
    InvoiceNotPayableError,
    PaymentAlreadyVoidError,
    PaymentCodeNotThreeError,
)
from products.accounts.models import (
    PAYABLE_INVOICE_STATUSES,
    AgentPayout,
    DepositKind,
    Invoice,
    InvoiceItem,
    InvoiceStatus,
    PaymentAllocation,
    PaymentMode,
    PaymentReceived,
    PaymentStatus,
)
from products.accounts.receivables.selectors import live_invoice
from products.dms.sales.models import Enquiry, Quotation
from products.dms.sales.selectors import visible_quotes_q
from products.dms.sales.services import locked_enquiry
from products.shared.exceptions import InvalidStatusMoveError
from products.shared.models import (
    Contact,
    Customer,
    ProductCatalog,
    RecordFile,
    SalesDocument,
    SalesOrder,
    SalesOrderStatus,
    TaxMode,
)
from products.shared.numbering import next_in_series, short_financial_year
from products.shared.services.banks import bank_for_record
from products.shared.services.files import keep_files
from products.shared.services.history import move_status, record_change
from products.shared.services.items import assert_lines_fit, line_text
from products.shared.services.sales_orders import get_order
from shared.exceptions import ConflictError, InvalidInputError, field_error, not_found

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
    head = f"IN/{code}/{short_financial_year(invoice_date)}/"
    number = next_in_series(Invoice, "invoice_no", head, territory_id)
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


def work_out_totals(invoice: Invoice, lines: list[InvoiceItem]) -> None:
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


def _checked_gstin(value: str | None, field: str) -> str:
    gstin = (value or "").strip().upper()
    if gstin and not is_valid_gstin(gstin):
        raise field_error(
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
        raise field_error("place_of_supply", "unknown_state", "Pick a state from the list.")
    return GST_STATES[code], code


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
        description = line_text(product_id, "", line.get("description") or "")
        quantity = int(line.get("quantity") or 0)
        base = Decimal(str(line.get("base_price") or 0))
        margin = Decimal(str(line.get("margin") or 0))
        gst_rate = Decimal(str(line.get("gst_rate") if line.get("gst_rate") is not None else 18))
        if not description:
            raise field_error(
                "lines", "description", f"Line {number}: pick an item or type a description."
            )
        if quantity < 1:
            raise field_error("lines", "quantity", f"Line {number} needs a quantity of 1 or more.")
        if base < 0 or margin < 0 or not Decimal("0") <= gst_rate <= Decimal("100"):
            raise field_error("lines", "amount", f"Line {number}: a negative price or bad tax %.")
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
        order = get_order(order_id)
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
            raise field_error(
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
        bank = bank_for_record(
            bank_account_id,
            territory_id,
            field="bank_account_id",
            kept_id=quote.bank_account_id if quote is not None else None,
        )

    invoice = Invoice(
        enquiry=enquiry,
        sales_order=order,
        customer=company,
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
                  line_text(line.product_id, line.item_name, line.description),
                  line.hsn_code, line.unit, line.quantity,
                  line.locked_base_price, line.locked_margin, line.locked_gst_rate)
            for line in order.items.all()
        ]
    else:
        # R3: every item a standalone invoice names fits its territory.
        assert_lines_fit([line.get("product_id") for line in lines or ()], territory_id)
        items = _typed_lines(lines)
    work_out_totals(invoice, items)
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
        order = get_order(choices["order_id"])
        if order.enquiry_id:
            locked_enquiry(order.enquiry_id)
        order = SalesOrder.objects.select_for_update().get(id=order.id)
        existing = live_invoice(order)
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
        if invoice.customer is None and invoice.contact is None:
            raise field_error(
                "customer",
                "required",
                "Pick the company or the contact, or add a new one.",
            )
    if not invoice.buyer_name:
        raise field_error("to_details.buyer_name", "required", "The customer needs a name.")
    if not items:
        raise field_error("lines", "required", "Add at least one item.")
    territory = Territory.objects.using("default").get(pk=invoice.territory_id)
    if not is_valid_territory_code(territory.code or ""):
        raise InvoiceCodeNotThreeError(territory.display_name, territory.code or "")
    if not invoice.seller_gstin:
        raise field_error(
            "seller_gstin",
            "seller_gstin_required",
            f"Enter {territory.display_name}'s GSTIN. It is saved on the territory for every "
            "later invoice.",
            message=f"{territory.display_name} has no GSTIN. Enter it to create the invoice.",
        )
    if not invoice.place_of_supply_code:
        raise field_error(
            "place_of_supply",
            "place_of_supply_required",
            "Pick the state the goods or services are supplied to.",
            message="Pick the place of supply: it decides CGST + SGST or IGST.",
        )

    company = invoice.customer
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
            record_change(
                enquiry=order.enquiry,
                document=SalesDocument.INVOICE,
                document_id=invoice.id,
                from_status="",
                to_status=InvoiceStatus.SENT,
                actor_user_id=actor_user_id,
            )
        move_status(order, SalesOrderStatus.INVOICED, actor_user_id=actor_user_id)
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
    from products.accounts.receivables.selectors import get_invoice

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
        locked_enquiry(invoice.enquiry_id)
    invoice = Invoice.all_territories.select_for_update().get(id=invoice.id)
    if not (reason or "").strip():
        raise field_error("reason", "required", "Say why it is voided.")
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
            record_change(
                enquiry=order.enquiry,
                document=SalesDocument.INVOICE,
                document_id=invoice.id,
                from_status=InvoiceStatus.SENT,
                to_status=InvoiceStatus.VOID,
                actor_user_id=actor_user_id,
                reason=invoice.void_reason,
            )
        move_status(order, SalesOrderStatus.CONFIRMED, actor_user_id=actor_user_id,
              reason="Invoice voided")
        if quote is not None and quote.commission_status == "PAYABLE":
            quote.commission_status = "PENDING"
            quote.save(update_fields=["commission_status"])
    return invoice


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

    keep_files(
        proof_files, actor_user_id=actor_user_id, any_kind=True, commission_payout=payout
    )

    # Re-calculate total paid so far
    total_paid = sum((p.amount for p in quote.payouts.all()), Decimal("0"))
    quote.updated_by_user_id = actor_user_id

    if total_paid >= quote.commission_amount:
        quote.commission_status = "PAID"
    else:
        quote.commission_status = "PARTIALLY_PAID"

    quote.save(
        update_fields=[
            "commission_status",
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

    keep_files(
        proof_files, actor_user_id=actor_user_id, any_kind=True, commission_payout=payout
    )

    total_paid = sum((p.amount for p in enquiry.lead_fee_payouts.all()), Decimal("0"))
    enquiry.updated_by_user_id = actor_user_id

    if total_paid >= enquiry.lead_fee:
        enquiry.lead_fee_status = "PAID"
    else:
        enquiry.lead_fee_status = "PARTIALLY_PAID"

    enquiry.save(
        update_fields=[
            "lead_fee_status",
            "updated_by_user_id",
        ]
    )
    return enquiry


# ============================================================================
# Payments Received (customer receipts allocated against open invoices)
# ============================================================================


def sync_order_status(order: SalesOrder, *, actor_user_id: uuid.UUID | None) -> SalesOrder:
    """Keep a sales order's INVOICED/PARTIALLY_PAID/PAID status in sync with its live invoice."""
    live = live_invoice(order)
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
        move_status(order, target, actor_user_id=actor_user_id)
    return order


def _generate_payment_number(territory_id: uuid.UUID, payment_date: datetime.date) -> str:
    """PAY/<3-char CODE>/<FY4>/<NNNN>, e.g. PAY/DLM/2627/0001."""
    from core.organizations.models import Territory

    territory = Territory.objects.using("default").get(pk=territory_id)
    code = territory.code or ""
    if not is_valid_territory_code(code):
        raise PaymentCodeNotThreeError(territory.display_name, code)
    head = f"PAY/{code}/{short_financial_year(payment_date)}/"
    return next_in_series(PaymentReceived, "payment_no", head, territory_id)


def _get_payment(payment_id: uuid.UUID | str) -> PaymentReceived:
    from products.accounts.receivables.selectors import get_payment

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
        record_change(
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
        raise field_error("amount", "positive", "Payment amount must be greater than 0.")

    try:
        charges_dec = _paise(bank_charges or 0)
    except Exception as exc:
        raise InvalidInputError(message="Enter valid bank charges.") from exc
    if charges_dec < Decimal("0.00"):
        raise field_error("bank_charges", "non_negative", "Bank charges cannot be negative.")

    if mode not in PaymentMode.values:
        raise field_error("mode", "invalid", "Choose a valid payment mode.")
    if deposit_kind not in DepositKind.values:
        raise field_error("deposit_kind", "invalid", "Choose a valid deposit destination.")

    bank = None
    if deposit_kind == DepositKind.BANK:
        if not bank_account_id:
            raise field_error(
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
        raise field_error(
            "contact", "not_of_company", "That contact is not attached to this company."
        )

    # Infer customer from first invoice if not explicitly supplied.
    first_inv = locked_by_id[parsed_allocs[0][0]]
    if company is None and contact is None:
        company = first_inv.customer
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
        if company is not None and inv.customer_id and inv.customer_id != company.id:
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
        bank = bank_for_record(
            bank_account_id,
            file_territory_id,
            *{inv.territory_id for inv in locked_by_id.values()},
            field="bank_account_id",
        )
    payment_no = _generate_payment_number(file_territory_id, day)

    payment = PaymentReceived.objects.create(
        territory_id=file_territory_id,
        customer=company,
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

    keep_files(proof_files, actor_user_id=actor_user_id, any_kind=True, payment_received=payment)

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
        raise field_error("reason", "required", "Say why it is voided.")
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
) -> RecordFile:
    """Attach a proof file to an existing recorded payment."""
    payment = _get_payment(payment_id)
    if payment.status == PaymentStatus.VOID:
        raise PaymentAlreadyVoidError()
    return keep_files(
        [file], actor_user_id=actor_user_id, any_kind=True, payment_received=payment
    )[0]
