"""Business logic for the Accounts product, delegating to shared sales/finance services."""

from __future__ import annotations

import datetime
import uuid
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

from config.transactions import tenant_atomic
from core.organizations.identifiers import gst_state_code, is_valid_territory_code
from core.organizations.models import Territory
from products.dms.numbering import next_number
from products.dms.purchase import receiving
from products.dms.purchase import services as purchase_services
from products.dms.purchase.exceptions import PurchaseOrderNotFoundError, VendorNotFoundError
from products.dms.purchase.models import PurchaseOrder, PurchaseOrderStatus, Vendor
from products.dms.sales import services as sales_services
from products.dms.sales.models import (
    BankAccount,
    Contact,
    Customer,
    Invoice,
    InvoiceItem,
    InvoiceReturnStatus,
    InvoiceStatus,
    PaymentMode,
    ProductCatalog,
    SalesOrder,
    TaxMode,
)
from products.inventory import services as inventory_services
from shared.exceptions import ConflictError, InvalidInputError, NotFoundError

from . import selectors
from .exceptions import (
    AlreadyVoidError,
    BillCodeNotThreeError,
    BillNotFoundError,
    BillNotPayableError,
    BillNotVoidableError,
    DuplicateVendorBillNumberError,
    InvalidPaymentMadeError,
    PaymentMadeCodeNotThreeError,
    PurchaseOrderAlreadyBilledError,
    PurchaseOrderNotBillableError,
)
from .models import (
    LIVE_BILL_STATUSES,
    PAYABLE_BILL_STATUSES,
    Bill,
    BillAttachment,
    BillItem,
    BillStatus,
    CreditNote,
    CreditNoteApplication,
    CreditNoteApplicationKind,
    CreditNoteItem,
    CreditNoteStatus,
    PaidThrough,
    PaymentMade,
    PaymentMadeAllocation,
    PaymentMadeAttachment,
    PaymentMadeStatus,
    SalesReturn,
    SalesReturnItem,
    SalesReturnStatus,
)

create_sales_order = sales_services.create_sales_order
record_payment = sales_services.record_payment
create_bank_account = sales_services.create_bank_account
create_customer = sales_services.create_customer
update_customer = sales_services.update_customer
create_item = sales_services.create_item
update_item = sales_services.update_item
set_item_active = sales_services.set_item_active
create_vendor = purchase_services.create_vendor
update_vendor = purchase_services.update_vendor
set_vendor_status = purchase_services.set_vendor_status
create_purchase_order = purchase_services.create_purchase_order
update_purchase_order = purchase_services.update_purchase_order
add_purchase_order_attachments = purchase_services.add_purchase_order_attachments
send_purchase_order = purchase_services.send_purchase_order
delete_purchase_order = purchase_services.delete_purchase_order


def _paise(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _resolve_tax_mode(seller_code: str, supply_code: str, explicit: str | None = None) -> str:
    if explicit in (TaxMode.INTRA, TaxMode.INTER):
        return explicit
    if seller_code and supply_code and seller_code != supply_code:
        return TaxMode.INTER
    return TaxMode.INTRA


def _line_products(lines: list[dict], territory_id, *source_lines) -> dict[str, ProductCatalog]:
    """
    The items these lines name, by id (R3, the owner 2026-12-18): one NEW here fits the
    record's territory; one already on the record it comes from (`source_lines`: the
    invoice's, purchase order's, return's) is kept whatever happened to it since.
    """
    wanted = [str(line["product_id"]) for line in lines if line.get("product_id")]
    kept: set = set()
    for rows in source_lines:
        kept.update(rows.exclude(product_id=None).values_list("product_id", flat=True))
    sales_services.assert_lines_fit(wanted, territory_id, kept=kept)
    return {str(p.pk): p for p in ProductCatalog.all_territories.filter(pk__in=wanted)}


def _build_return_items(sr: SalesReturn, items: list[dict], *kept) -> list[SalesReturnItem]:
    sources = [*kept]
    if sr.invoice_id:
        sources.append(sr.invoice.items)
    if sr.sales_order_id:
        sources.append(sr.sales_order.items)
    products = _line_products(items, sr.territory_id, *sources)
    built: list[SalesReturnItem] = []
    for raw in items:
        qty = int(raw.get("quantity") or 0)
        if qty <= 0:
            raise InvalidInputError("Each returned item must have a positive quantity.")
        product_id = raw.get("product_id")
        product = products.get(str(product_id)) if product_id else None
        description = (raw.get("description") or (product.name if product else "")).strip()
        if not description:
            raise InvalidInputError("Each returned item needs a description.")
        built.append(
            SalesReturnItem(
                territory_id=sr.territory_id,
                sales_return=sr,
                product=product,
                invoice_item_id=raw.get("invoice_item_id") or None,
                description=description,
                hsn_code=(raw.get("hsn_code") or (product.hsn_code if product else "")).strip(),
                unit=(raw.get("unit") or (product.unit if product else "")).strip(),
                quantity=qty,
                rate=_paise(raw.get("rate") or 0),
                gst_rate=_paise(raw.get("gst_rate") if raw.get("gst_rate") is not None else 18),
            )
        )
    return built


# ---- Returns against an invoice ---------------------------------------------
# (the owner, 2026-12-15) A return linked to an invoice takes ITS lines: each
# line names the invoice line it returns, and no line comes back more times than
# it was invoiced, across every return not cancelled. The invoice keeps its
# payment status and carries a Returned / Partially returned TAG, worked out from
# RECEIVED returns. Marking a return received raises its credit note at the
# invoice's own rates, and applies it to whatever is still due on that invoice.


def _returned_so_far(invoice_id, *, statuses, exclude_return_id=None) -> dict:
    """Invoice line id -> quantity on this invoice's returns in `statuses`."""
    rows = SalesReturnItem.all_territories.filter(
        sales_return__invoice_id=invoice_id,
        sales_return__status__in=statuses,
        invoice_item_id__isnull=False,
    )
    if exclude_return_id:
        rows = rows.exclude(sales_return_id=exclude_return_id)
    out: dict = {}
    for row in rows.values("invoice_item_id", "quantity"):
        out[row["invoice_item_id"]] = out.get(row["invoice_item_id"], 0) + row["quantity"]
    return out


def _check_return_lines(invoice, items: list[dict], *, exclude_return_id=None) -> None:
    """A return against an invoice: only its lines, never more than is left to return."""
    if invoice is None:
        return
    lines = {str(i.pk): i for i in InvoiceItem.all_territories.filter(invoice_id=invoice.pk)}
    taken = _returned_so_far(
        invoice.pk,
        statuses=(SalesReturnStatus.DRAFT, SalesReturnStatus.RECEIVED),
        exclude_return_id=exclude_return_id,
    )
    asked: dict[str, int] = {}
    for raw in items:
        key = str(raw.get("invoice_item_id") or "")
        if key not in lines:
            raise InvalidInputError(
                f"Every line of a return against {invoice.invoice_no} must be one of its lines."
            )
        asked[key] = asked.get(key, 0) + int(raw.get("quantity") or 0)
    for key, qty in asked.items():
        line = lines[key]
        left = line.quantity - taken.get(line.pk, 0)
        if qty > left:
            raise ConflictError(
                code="return_exceeds_invoice",
                message=(
                    f"{line.description}: {qty} returned, but only {max(left, 0)} of the "
                    f"{line.quantity} invoiced are left to return."
                ),
            )


def refresh_invoice_return_status(invoice_id) -> str:
    """Work out the invoice's Returned tag from its RECEIVED returns, and set it."""
    lines = list(InvoiceItem.all_territories.filter(invoice_id=invoice_id))
    back = _returned_so_far(invoice_id, statuses=(SalesReturnStatus.RECEIVED,))
    if not back:
        status = InvoiceReturnStatus.NONE
    elif lines and all(back.get(line.pk, 0) >= line.quantity for line in lines):
        status = InvoiceReturnStatus.RETURNED
    else:
        status = InvoiceReturnStatus.PARTIALLY_RETURNED
    sales_services.set_invoice_return_status(invoice_id=invoice_id, return_status=status)
    return status


def live_credit_note_for_return(return_id):
    return (
        CreditNote.all_territories.filter(sales_return_id=return_id)
        .exclude(status=CreditNoteStatus.VOID)
        .first()
    )


def _check_invoice_of_order(invoice, order) -> None:
    """
    THE INVOICE DECIDES (the owner, 2026-12-16): a return names an order and an
    invoice only when the invoice is that order's -- never two that disagree.
    """
    if order is not None and invoice.sales_order_id != order.pk:
        raise ConflictError(
            code="invoice_of_another_order",
            message=f"{invoice.invoice_no} is not an invoice of {order.order_no}.",
        )


@tenant_atomic
def create_sales_return(
    *,
    territory_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    items: list[dict],
    return_date: datetime.date | None = None,
    customer_id: uuid.UUID | None = None,
    contact_id: uuid.UUID | None = None,
    sales_order_id: uuid.UUID | None = None,
    invoice_id: uuid.UUID | None = None,
    customer_name: str = "",
    reason: str = "",
    notes: str = "",
) -> SalesReturn:
    if not items:
        raise InvalidInputError("Add at least one item to the sales return.")

    invoice = Invoice.objects.filter(id=invoice_id).first() if invoice_id else None
    if invoice_id and invoice is None:
        raise NotFoundError("Invoice not found.")
    order = SalesOrder.objects.filter(id=sales_order_id).first() if sales_order_id else None
    if sales_order_id and order is None:
        raise NotFoundError("Sales order not found.")

    if invoice is not None:
        _check_invoice_of_order(invoice, order)
        customer_id = customer_id or invoice.company_id
        contact_id = contact_id or invoice.contact_id
        order = order or invoice.sales_order
        customer_name = customer_name or invoice.buyer_name
        territory_id = invoice.territory_id
    elif order is not None:
        customer_id = customer_id or order.company_id
        contact_id = contact_id or order.contact_id
        customer_name = customer_name or order.customer_name
        territory_id = order.territory_id

    customer = Customer.objects.filter(id=customer_id).first() if customer_id else None
    contact = Contact.objects.filter(id=contact_id).first() if contact_id else None
    resolved_name = (customer_name or (customer.name if customer else "")).strip()
    if not resolved_name:
        raise InvalidInputError("Select a customer or enter a customer name.")
    if invoice is not None and invoice.status == InvoiceStatus.VOID:
        raise ConflictError(code="invoice_void", message="A void invoice cannot be returned.")
    _check_return_lines(invoice, items)

    return_no = next_number(SalesReturn, "return_no", "SR", territory_id)
    sr = SalesReturn.objects.create(
        territory_id=territory_id,
        return_no=return_no,
        status=SalesReturnStatus.DRAFT,
        return_date=return_date or timezone.localdate(),
        customer=customer,
        contact=contact,
        sales_order=order,
        invoice=invoice,
        customer_name=resolved_name,
        reason=reason.strip(),
        notes=notes.strip(),
    )
    SalesReturnItem.objects.bulk_create(_build_return_items(sr, items))
    return sr


@tenant_atomic
def update_sales_return(
    *,
    return_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    items: list[dict] | None = None,
    **fields,
) -> SalesReturn:
    sr = SalesReturn.objects.select_for_update().filter(id=return_id).first()
    if sr is None:
        raise NotFoundError("Sales return not found.")
    if sr.status != SalesReturnStatus.DRAFT:
        raise ConflictError(
            code="sales_return_locked",
            message="Only draft sales returns can be edited.",
        )

    for attr in ("return_date", "customer_name", "reason", "notes"):
        if attr in fields and fields[attr] is not None:
            val = fields[attr]
            setattr(sr, attr, val.strip() if isinstance(val, str) else val)
    for fk_attr in ("customer_id", "contact_id", "sales_order_id", "invoice_id"):
        if fk_attr in fields:
            setattr(sr, fk_attr, fields[fk_attr] or None)
    if sr.invoice_id:
        if sr.invoice.status == InvoiceStatus.VOID:
            raise ConflictError(code="invoice_void", message="A void invoice cannot be returned.")
        if "sales_order_id" not in fields:
            sr.sales_order_id = sr.invoice.sales_order_id
        _check_invoice_of_order(sr.invoice, sr.sales_order)
    if sr.customer_id and not sr.customer_name:
        cust = Customer.objects.filter(id=sr.customer_id).first()
        if cust:
            sr.customer_name = cust.name
    sr.save()

    if items is not None:
        if not items:
            raise InvalidInputError("Add at least one item to the sales return.")
        _check_return_lines(sr.invoice, items, exclude_return_id=sr.pk)
        built = _build_return_items(sr, items, sr.items)
        sr.items.all().delete()
        SalesReturnItem.objects.bulk_create(built)
    return sr


@tenant_atomic
def create_invoice(*, actor_user_id: uuid.UUID, **choices) -> Invoice:
    """
    Create invoice, and its goods leave stock (the owner, 2026-12-22): a tracked item
    cannot be invoiced beyond what is on hand -- the whole invoice is refused, naming
    every short item.
    """
    invoice = sales_services.create_invoice(actor_user_id=actor_user_id, **choices)
    inventory_services.stock_out_for_invoice(invoice=invoice, actor_user_id=actor_user_id)
    return invoice


@tenant_atomic
def void_invoice(*, invoice_id: uuid.UUID, actor_user_id: uuid.UUID, reason: str) -> Invoice:
    """Void an invoice; whatever stock it took out comes back."""
    invoice = sales_services.void_invoice(
        invoice_id=invoice_id, actor_user_id=actor_user_id, reason=reason
    )
    inventory_services.stock_back_for_void_invoice(
        invoice=Invoice.all_territories.get(pk=invoice_id), actor_user_id=actor_user_id
    )
    return invoice


@tenant_atomic
def receive_sales_return(*, return_id: uuid.UUID, actor_user_id: uuid.UUID) -> SalesReturn:
    sr = SalesReturn.objects.select_for_update().filter(id=return_id).first()
    if sr is None:
        raise NotFoundError("Sales return not found.")
    if sr.status != SalesReturnStatus.DRAFT:
        raise ConflictError(
            code="sales_return_invalid_status",
            message="Only draft sales returns can be marked received.",
        )
    sr.status = SalesReturnStatus.RECEIVED
    sr.received_at = timezone.now()
    sr.save(update_fields=["status", "received_at", "updated_at"])
    if sr.invoice_id:
        refresh_invoice_return_status(sr.invoice_id)
    # The goods are back on the shelf (the owner, 2026-12-22).
    inventory_services.stock_in_for_sales_return(sales_return=sr, actor_user_id=actor_user_id)
    _credit_for_return(sr, actor_user_id=actor_user_id)
    return sr


def _credit_for_return(sr: SalesReturn, *, actor_user_id) -> CreditNote:
    """
    THE RETURN'S CREDIT NOTE, raised when its goods are received (the owner,
    2026-12-15): its lines at the invoice's own rates and GST (or the return's,
    when standalone). If that invoice still has something due, the credit is
    applied to it at once; otherwise it stays Open to refund or apply elsewhere.
    """
    invoice_lines = (
        {i.pk: i for i in InvoiceItem.all_territories.filter(invoice_id=sr.invoice_id)}
        if sr.invoice_id
        else {}
    )
    items = []
    for line in sr.items.all():
        source = invoice_lines.get(line.invoice_item_id)
        items.append(
            {
                "product_id": (source.product_id if source else line.product_id),
                "description": line.description,
                "hsn_code": line.hsn_code,
                "unit": line.unit,
                "quantity": line.quantity,
                "rate": source.rate if source else line.rate,
                "gst_rate": source.gst_rate if source else line.gst_rate,
            }
        )
    cn = create_credit_note(
        territory_id=sr.territory_id,
        actor_user_id=actor_user_id,
        items=items,
        sales_return_id=sr.pk,
        invoice_id=sr.invoice_id,
        customer_id=sr.customer_id,
        contact_id=sr.contact_id,
        reason=sr.reason or f"Goods returned on {sr.return_no}",
    )
    if sr.invoice_id:
        invoice = Invoice.all_territories.filter(pk=sr.invoice_id).first()
        if invoice and invoice.status in (InvoiceStatus.SENT, InvoiceStatus.PARTIALLY_PAID):
            amount = min(cn.balance_remaining, invoice.balance_due)
            if amount > Decimal("0.00"):
                apply_credit_to_invoice(
                    credit_note_id=cn.pk,
                    invoice_id=invoice.pk,
                    amount=amount,
                    notes=f"Applied when {sr.return_no} was received",
                    actor_user_id=actor_user_id,
                )
                cn.refresh_from_db()
    return cn


@tenant_atomic
def cancel_sales_return(*, return_id: uuid.UUID, actor_user_id: uuid.UUID) -> SalesReturn:
    sr = SalesReturn.objects.select_for_update().filter(id=return_id).first()
    if sr is None:
        raise NotFoundError("Sales return not found.")
    if sr.status != SalesReturnStatus.DRAFT:
        raise ConflictError(
            code="sales_return_invalid_status",
            message="Only draft sales returns can be cancelled.",
        )
    sr.status = SalesReturnStatus.CANCELLED
    sr.cancelled_at = timezone.now()
    sr.save(update_fields=["status", "cancelled_at", "updated_at"])
    return sr


@tenant_atomic
def delete_sales_return(*, return_id: uuid.UUID) -> None:
    sr = SalesReturn.objects.select_for_update().filter(id=return_id).first()
    if sr is None:
        raise NotFoundError("Sales return not found.")
    if sr.status != SalesReturnStatus.DRAFT:
        raise ConflictError(
            code="sales_return_locked",
            message="Only draft sales returns can be deleted.",
        )
    if sr.credit_notes.exists():
        raise ConflictError(
            code="sales_return_has_credit_note",
            message="Cannot delete a sales return linked to a credit note.",
        )
    sr.delete()


def _build_credit_note_items(
    cn: CreditNote, items: list[dict], tax_mode: str
) -> tuple[list[CreditNoteItem], Decimal, Decimal, Decimal, Decimal]:
    products = _line_products(
        items,
        cn.territory_id,
        *(source.items for source in (cn.invoice, cn.sales_return) if source is not None),
    )
    built: list[CreditNoteItem] = []
    subtotal = Decimal("0.00")
    cgst_total = Decimal("0.00")
    sgst_total = Decimal("0.00")
    igst_total = Decimal("0.00")

    for raw in items:
        qty = int(raw.get("quantity") or 0)
        if qty <= 0:
            raise InvalidInputError("Each credit note item must have a positive quantity.")
        product_id = raw.get("product_id")
        product = products.get(str(product_id)) if product_id else None
        description = (raw.get("description") or (product.name if product else "")).strip()
        if not description:
            raise InvalidInputError("Each credit note item needs a description.")

        rate = _paise(raw.get("rate") or 0)
        gst_rate = _paise(raw.get("gst_rate") if raw.get("gst_rate") is not None else 18)
        taxable = _paise(rate * qty)
        tax = _paise(taxable * gst_rate / Decimal("100"))
        if tax_mode == TaxMode.INTER:
            cgst_amt = Decimal("0.00")
            sgst_amt = Decimal("0.00")
            igst_amt = tax
        else:
            cgst_amt = _paise(tax / Decimal("2"))
            sgst_amt = tax - cgst_amt
            igst_amt = Decimal("0.00")
        line_total = taxable + cgst_amt + sgst_amt + igst_amt

        subtotal += taxable
        cgst_total += cgst_amt
        sgst_total += sgst_amt
        igst_total += igst_amt

        built.append(
            CreditNoteItem(
                territory_id=cn.territory_id,
                credit_note=cn,
                product=product,
                description=description,
                hsn_code=(raw.get("hsn_code") or (product.hsn_code if product else "")).strip(),
                unit=(raw.get("unit") or (product.unit if product else "")).strip(),
                quantity=qty,
                rate=rate,
                gst_rate=gst_rate,
                taxable_amount=taxable,
                cgst_amount=cgst_amt,
                sgst_amount=sgst_amt,
                igst_amount=igst_amt,
                total_amount=line_total,
            )
        )
    return built, subtotal, cgst_total, sgst_total, igst_total


def _check_invoice_credit_room(invoice: Invoice, total: Decimal) -> None:
    """
    AN INVOICE IS NEVER CREDITED FOR MORE THAN IT WAS FOR (2026-12-16): its live
    credit notes together stay within its total.
    """
    credited = sum(
        CreditNote.all_territories.filter(invoice_id=invoice.pk)
        .exclude(status=CreditNoteStatus.VOID)
        .values_list("total", flat=True),
        Decimal("0.00"),
    )
    room = _paise(invoice.total - credited)
    if total > room:
        raise ConflictError(
            code="credit_exceeds_invoice",
            message=f"{invoice.invoice_no} is for {invoice.total}; {credited} is already "
            f"credited, so at most {max(room, Decimal('0.00'))} can be credited now.",
        )


@tenant_atomic
def create_credit_note(
    *,
    territory_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    items: list[dict],
    credit_date: datetime.date | None = None,
    customer_id: uuid.UUID | None = None,
    contact_id: uuid.UUID | None = None,
    invoice_id: uuid.UUID | None = None,
    sales_return_id: uuid.UUID | None = None,
    reason: str = "",
    buyer_name: str = "",
    buyer_gstin: str = "",
    place_of_supply: str = "",
    tax_mode: str | None = None,
    notes: str = "",
) -> CreditNote:
    if not items:
        raise InvalidInputError("Add at least one item to the credit note.")

    sales_return = (
        SalesReturn.objects.filter(id=sales_return_id).first() if sales_return_id else None
    )
    if sales_return_id and sales_return is None:
        raise NotFoundError("Sales return not found.")
    if sales_return is not None:
        if sales_return.status != SalesReturnStatus.RECEIVED:
            raise ConflictError(
                code="sales_return_not_received",
                message="A credit note is raised once the returned goods are received.",
            )
        existing = live_credit_note_for_return(sales_return.pk)
        if existing is not None:
            raise ConflictError(
                code="sales_return_already_credited",
                message=f"{sales_return.return_no} already has credit note "
                f"{existing.credit_note_no}.",
            )

    invoice = Invoice.objects.filter(id=invoice_id).first() if invoice_id else None
    if invoice_id and invoice is None:
        raise NotFoundError("Invoice not found.")
    if invoice is None and sales_return is not None and sales_return.invoice_id:
        invoice = sales_return.invoice

    if invoice is not None:
        if invoice.status == InvoiceStatus.VOID:
            raise ConflictError(code="invoice_void", message="A void invoice cannot be credited.")
        territory_id = invoice.territory_id
        customer_id = customer_id or invoice.company_id
        contact_id = contact_id or invoice.contact_id
        buyer_name = buyer_name or invoice.buyer_name
        buyer_gstin = buyer_gstin or invoice.buyer_gstin
        place_of_supply = place_of_supply or invoice.place_of_supply
        tax_mode = tax_mode or invoice.tax_mode
        seller_name = invoice.seller_name
        seller_gstin = invoice.seller_gstin
        seller_state = invoice.seller_state
        seller_state_code = invoice.seller_state_code
    else:
        if sales_return is not None:
            territory_id = sales_return.territory_id
            customer_id = customer_id or sales_return.customer_id
            contact_id = contact_id or sales_return.contact_id
            buyer_name = buyer_name or sales_return.customer_name
        territory = Territory.objects.filter(id=territory_id).first()
        seller_name = territory.name if territory else ""
        seller_gstin = getattr(territory, "gstin", "") or ""
        seller_state = getattr(territory, "state", "") or ""
        seller_state_code = (
            getattr(territory, "state_code", "") or gst_state_code(seller_state) or ""
        )

    customer = Customer.objects.filter(id=customer_id).first() if customer_id else None
    contact = Contact.objects.filter(id=contact_id).first() if contact_id else None
    resolved_buyer = (buyer_name or (customer.name if customer else "")).strip()
    if not resolved_buyer:
        raise InvalidInputError("Select a customer or enter a buyer name.")

    if not buyer_gstin and customer:
        buyer_gstin = customer.gstin or ""
    if not place_of_supply and customer:
        place_of_supply = customer.place_of_supply or ""

    supply_code = gst_state_code(place_of_supply) if place_of_supply else ""
    resolved_tax_mode = _resolve_tax_mode(seller_state_code, supply_code, tax_mode)

    credit_note_no = next_number(CreditNote, "credit_note_no", "CN", territory_id)
    cn = CreditNote(
        territory_id=territory_id,
        credit_note_no=credit_note_no,
        status=CreditNoteStatus.OPEN,
        credit_date=credit_date or timezone.localdate(),
        customer=customer,
        contact=contact,
        invoice=invoice,
        sales_return=sales_return,
        reason=reason.strip(),
        seller_name=seller_name,
        seller_gstin=seller_gstin,
        seller_state=seller_state,
        seller_state_code=seller_state_code,
        buyer_name=resolved_buyer,
        buyer_gstin=buyer_gstin.strip(),
        place_of_supply=place_of_supply.strip(),
        place_of_supply_code=supply_code,
        tax_mode=resolved_tax_mode,
        notes=notes.strip(),
    )
    built_items, subtotal, cgst_t, sgst_t, igst_t = _build_credit_note_items(
        cn, items, resolved_tax_mode
    )
    grand = subtotal + cgst_t + sgst_t + igst_t
    rounded = grand.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    round_off = rounded - grand
    total = rounded

    if invoice is not None:
        _check_invoice_credit_room(invoice, total)

    cn.subtotal = subtotal
    cn.cgst = cgst_t
    cn.sgst = sgst_t
    cn.igst = igst_t
    cn.round_off = round_off
    cn.total = total
    cn.credits_used = Decimal("0.00")
    cn.balance_remaining = total
    cn.save()
    CreditNoteItem.objects.bulk_create(built_items)
    return cn


def _same_customer(cn: CreditNote, invoice: Invoice) -> bool:
    """
    A credit goes only to ITS customer's invoices: by the customer record when
    both have one, else by name -- a note typed for a name-only buyer used to
    fit anybody's invoice (found 2026-12-16).
    """
    if cn.customer_id or invoice.company_id:
        return cn.customer_id == invoice.company_id
    return cn.buyer_name.strip().lower() == invoice.buyer_name.strip().lower()


def _check_use_date(cn: CreditNote, day: datetime.date | None) -> datetime.date:
    """A credit is used on or after the day it was raised, never before."""
    day = day or timezone.localdate()
    if day < cn.credit_date:
        raise InvalidInputError(
            f"{cn.credit_note_no} was raised on {cn.credit_date:%d %b %Y}; it cannot be "
            "used on an earlier date."
        )
    return day


@tenant_atomic
def apply_credit_to_invoice(
    *,
    credit_note_id: uuid.UUID,
    invoice_id: uuid.UUID,
    amount: Decimal | str | float,
    applied_date: datetime.date | None = None,
    notes: str = "",
    actor_user_id: uuid.UUID,
) -> CreditNoteApplication:
    cn = CreditNote.objects.select_for_update().filter(id=credit_note_id).first()
    if cn is None:
        raise NotFoundError("Credit note not found.")
    if cn.status != CreditNoteStatus.OPEN:
        raise ConflictError(
            code="credit_note_not_open",
            message="Only open credit notes can be applied to an invoice.",
        )

    invoice = Invoice.objects.select_for_update().filter(id=invoice_id).first()
    if invoice is None:
        raise NotFoundError("Invoice not found.")
    if invoice.status in (InvoiceStatus.PAID, InvoiceStatus.VOID):
        raise ConflictError(
            code="invoice_cannot_receive_credit",
            message="Cannot apply credit to a paid or voided invoice.",
        )
    if not _same_customer(cn, invoice):
        raise ConflictError(
            code="credit_other_customer",
            message=f"{invoice.invoice_no} is another customer's invoice.",
        )

    apply_amount = _paise(amount)
    if apply_amount <= Decimal("0.00"):
        raise InvalidInputError("Amount must be greater than zero.")
    if apply_amount > cn.balance_remaining:
        raise InvalidInputError("Amount exceeds the credit note's remaining balance.")
    if apply_amount > invoice.balance_due:
        raise InvalidInputError("Amount exceeds the invoice's balance due.")

    app = CreditNoteApplication.objects.create(
        territory_id=cn.territory_id,
        credit_note=cn,
        kind=CreditNoteApplicationKind.INVOICE_CREDIT,
        invoice=invoice,
        applied_date=_check_use_date(cn, applied_date),
        amount=apply_amount,
        notes=notes.strip(),
    )

    # The invoice is Sales': its own service moves paid / balance / status and
    # its sales order, as a payment would.
    sales_services.apply_invoice_credit(
        invoice_id=invoice.pk,
        amount=apply_amount,
        actor_user_id=actor_user_id,
        reason=f"Credit note {cn.credit_note_no} applied",
    )

    cn.credits_used = _paise(cn.credits_used + apply_amount)
    cn.balance_remaining = _paise(cn.balance_remaining - apply_amount)
    if cn.balance_remaining <= Decimal("0.00"):
        cn.status = CreditNoteStatus.CLOSED
    cn.save(update_fields=["credits_used", "balance_remaining", "status", "updated_at"])
    return app


def _bank_money_leaves(bank_account_id, *territories) -> BankAccount | None:
    """The account a refund or a payment made goes out of: one of `paying_places`' own."""
    return sales_services._bank_for_record(
        bank_account_id, *selectors.paying_places(*territories), field="bank_account_id"
    )


@tenant_atomic
def refund_credit_note(
    *,
    credit_note_id: uuid.UUID,
    amount: Decimal | str | float,
    bank_account_id: uuid.UUID | None = None,
    payment_mode: str = "",
    reference_no: str = "",
    applied_date: datetime.date | None = None,
    notes: str = "",
    actor_user_id: uuid.UUID,
) -> CreditNoteApplication:
    cn = CreditNote.objects.select_for_update().filter(id=credit_note_id).first()
    if cn is None:
        raise NotFoundError("Credit note not found.")
    if cn.status != CreditNoteStatus.OPEN:
        raise ConflictError(
            code="credit_note_not_open",
            message="Only open credit notes can be refunded.",
        )

    refund_amount = _paise(amount)
    if refund_amount <= Decimal("0.00"):
        raise InvalidInputError("Refund amount must be greater than zero.")
    if refund_amount > cn.balance_remaining:
        raise InvalidInputError("Refund amount exceeds the credit note's remaining balance.")

    bank = _bank_money_leaves(bank_account_id, cn.territory_id)

    app = CreditNoteApplication.objects.create(
        territory_id=cn.territory_id,
        credit_note=cn,
        kind=CreditNoteApplicationKind.REFUND,
        bank_account=bank,
        payment_mode=payment_mode,
        reference_no=reference_no.strip(),
        applied_date=_check_use_date(cn, applied_date),
        amount=refund_amount,
        notes=notes.strip(),
    )

    cn.credits_used = _paise(cn.credits_used + refund_amount)
    cn.balance_remaining = _paise(cn.balance_remaining - refund_amount)
    if cn.balance_remaining <= Decimal("0.00"):
        cn.status = CreditNoteStatus.CLOSED
    cn.save(update_fields=["credits_used", "balance_remaining", "status", "updated_at"])
    return app


@tenant_atomic
def void_credit_note(
    *,
    credit_note_id: uuid.UUID,
    reason: str = "",
    actor_user_id: uuid.UUID,
) -> CreditNote:
    cn = CreditNote.objects.select_for_update().filter(id=credit_note_id).first()
    if cn is None:
        raise NotFoundError("Credit note not found.")
    if cn.status != CreditNoteStatus.OPEN:
        raise ConflictError(
            code="credit_note_not_open",
            message="Only open credit notes can be voided.",
        )
    if cn.credits_used > Decimal("0.00"):
        raise ConflictError(
            code="credit_note_in_use",
            message="Cannot void a credit note that has already been applied or refunded.",
        )
    if not (reason or "").strip():
        raise InvalidInputError("Say why it is voided.")
    cn.status = CreditNoteStatus.VOID
    cn.voided_at = timezone.now()
    cn.void_reason = reason.strip()
    cn.save(update_fields=["status", "voided_at", "void_reason", "updated_at"])
    return cn


# ---- Bills (vendor bills) ----------------------------------------------------
#
# Built the invoice's way (the owner, 2026-12-15): from a SENT purchase order --
# its vendor and lines, read-only, one live bill per order -- or standalone, a
# vendor picked and the lines typed. Nothing is saved until Create; a wrong bill
# is voided and made again. The GST maths are the purchase order's own.


def _generate_bill_number(territory_id: uuid.UUID, bill_date: datetime.date) -> str:
    """BL/<3-char code>/<FY4>/<NNNN>, e.g. BL/PUN/2627/0001 -- as POs and invoices."""
    territory = Territory.objects.using("default").get(pk=territory_id)
    code = territory.code or ""
    if not is_valid_territory_code(code):
        raise BillCodeNotThreeError(territory.display_name, code)
    head = f"BL/{code}/{sales_services._invoice_fy(bill_date)}/"
    return sales_services._next_in_series(Bill, "bill_no", head, territory_id)


def live_bill_for(purchase_order_id: uuid.UUID | str) -> Bill | None:
    """The order's bill that still counts, past the territory wall (one per order)."""
    return (
        Bill.all_territories.filter(
            purchase_order_id=purchase_order_id, status__in=LIVE_BILL_STATUSES
        )
        .order_by("-created_at")
        .first()
    )


def _billable_order(purchase_order_id: uuid.UUID | str, *, lock: bool = False) -> PurchaseOrder:
    qs = PurchaseOrder.objects.select_related("vendor").prefetch_related("items")
    if lock:
        qs = qs.select_for_update()
    po = qs.filter(pk=purchase_order_id).first()
    if po is None:
        raise PurchaseOrderNotFoundError()
    if po.status != PurchaseOrderStatus.SENT:
        raise PurchaseOrderNotBillableError(po.status)
    existing = live_bill_for(po.pk)
    if existing is not None:
        raise PurchaseOrderAlreadyBilledError(existing.bill_no)
    return po


def _order_lines(po: PurchaseOrder) -> list[dict]:
    return [
        {
            "product_id": item.product_id,
            "item_name": item.item_name,
            "description": item.description,
            "hsn_code": item.hsn_code,
            "unit": item.unit,
            "quantity": item.quantity,
            "rate": item.rate,
            "discount_pct": item.discount_pct,
            "gst_rate": item.gst_rate,
        }
        for item in po.items.all()
    ]


def _vendor_snapshot(vendor: Vendor) -> dict[str, str]:
    primary = vendor.primary_contact
    contact = (
        primary.name
        if primary
        else (" ".join(p for p in (vendor.salutation, vendor.first_name, vendor.last_name) if p))
    )
    return {
        "vendor_name": (vendor.company_name or vendor.name or "").strip(),
        "vendor_gstin": (vendor.gstin or "").strip().upper(),
        "vendor_pan": (vendor.pan or "").strip().upper(),
        "contact_person": (contact or "").strip(),
        "phone": (
            (primary.phone if primary else "") or vendor.mobile or vendor.work_phone or ""
        ).strip(),
        "email": ((primary.email if primary else "") or vendor.email or "").strip(),
        "vendor_address": (vendor.address("billing") or "").strip(),
        "source_of_supply": (vendor.source_of_supply or vendor.billing_state or "").strip(),
        # The vendor's credit period, or None when it has none (2026-12-19).
        "credit_days": vendor.credit_days,
        "credit_source": "vendor" if vendor.credit_days is not None else "",
    }


def _order_vendor_snapshot(po: PurchaseOrder) -> dict[str, str]:
    return {
        "vendor_name": po.vendor_name,
        "vendor_gstin": po.vendor_gst,
        "vendor_pan": po.vendor_pan,
        "contact_person": po.contact_person,
        "phone": po.phone,
        "email": po.email,
        "vendor_address": po.vendor_billing_address,
        "source_of_supply": po.source_of_supply,
        # The order's credit, else its vendor's (2026-12-19).
        # None when neither has one: only then does New Bill ask (the owner, 2026-12-19).
        "credit_days": (
            po.credit_days
            if po.credit_days is not None
            else (po.vendor.credit_days if po.vendor else None)
        ),
        "credit_source": (
            "order"
            if po.credit_days is not None
            else ("vendor" if po.vendor and po.vendor.credit_days is not None else "")
        ),
    }


def _buyer_snapshot(territory_id: uuid.UUID) -> dict[str, str]:
    snap = purchase_services._territory_from_snapshot(territory_id)
    return {
        "buyer_name": snap["company_name"],
        "buyer_gstin": snap["gst"],
        "buyer_pan": snap["pan"],
        "buyer_address": snap["address"],
        "buyer_state": snap["state"],
        "buyer_phone": snap["phone"],
        "buyer_email": snap["email"],
    }


def prepare_bill(
    *,
    purchase_order_id: uuid.UUID | str | None = None,
    territory_id: uuid.UUID | None = None,
) -> dict:
    """
    What the New Bill form starts from: who buys (locked), and -- from an order --
    its vendor and lines. Refuses an order that is not Sent or is billed already.
    """
    if purchase_order_id:
        po = _billable_order(purchase_order_id)
        return {
            "purchase_order_id": po.pk,
            "po_no": po.po_no,
            "vendor_id": po.vendor_id,
            # What the store has counted in; NOT_RECEIVED means this bill brings it in.
            "receive_status": receiving.receive_status(po),
            **_order_vendor_snapshot(po),
            **_buyer_snapshot(po.territory_id),
            "items": _order_lines(po),
        }
    if territory_id is None:
        raise InvalidInputError("Pick a purchase order or start a new bill.")
    return {
        "purchase_order_id": None,
        "po_no": "",
        "vendor_id": None,
        **_buyer_snapshot(territory_id),
        "items": [],
    }


def _save_bill_items(bill: Bill, lines: list[dict]) -> None:
    po = bill.purchase_order
    products = _line_products(lines, bill.territory_id, *([po.items] if po is not None else []))
    rows = []
    for idx, line in enumerate(lines):
        pid = str(line["product_id"]) if line.get("product_id") else None
        product = products.get(pid) if pid else None
        rows.append(
            BillItem(
                territory_id=bill.territory_id,
                created_by_user_id=bill.created_by_user_id,
                bill=bill,
                product=product,
                item_name=line["item_name"] or (product.name if product else ""),
                description=line["description"],
                hsn_code=line["hsn_code"] or (product.hsn_code if product else ""),
                unit=line["unit"] or (product.unit if product else ""),
                quantity=line["quantity"],
                rate=line["rate"],
                discount_pct=line["discount_pct"],
                gst_rate=line["gst_rate"],
                taxable_amount=line["taxable_amount"],
                gst_amount=line["gst_amount"],
                total_amount=line["total_amount"],
                sort_order=idx,
            )
        )
    BillItem.objects.bulk_create(rows)


def _work_out_bill(
    *,
    territory_id: uuid.UUID | None,
    vendor_bill_no: str,
    bill_date: datetime.date | None,
    purchase_order_id: uuid.UUID | str | None,
    vendor_id: uuid.UUID | str | None,
    items: list[dict] | None,
    notes: str,
    lock: bool = False,
    credit_days: int | None = None,
    due_date: datetime.date | None = None,
) -> tuple[dict, list[dict]]:
    """
    Everything a bill will say, worked out and checked -- shared by View & Confirm
    (`preview_bill`) and Create (`create_bill`), so what is shown is what is saved.
    FROM AN ORDER the order decides the vendor, the lines and where it is filed,
    whatever else was sent; STANDALONE a vendor must be picked (or added first)
    and at least one line typed.
    """
    vendor_bill_no = (vendor_bill_no or "").strip()
    if not vendor_bill_no:
        raise InvalidInputError("Enter the vendor's bill number.")
    bill_date = bill_date or timezone.localdate()

    po: PurchaseOrder | None = None
    if purchase_order_id:
        po = _billable_order(purchase_order_id, lock=lock)
        territory_id = po.territory_id
        vendor = po.vendor
        vendor_snap = _order_vendor_snapshot(po)
        lines = _order_lines(po)
    else:
        if not vendor_id:
            raise InvalidInputError("Pick the vendor, or add a new one.")
        vendor = Vendor.objects.prefetch_related("contacts").filter(pk=vendor_id).first()
        if vendor is None:
            raise VendorNotFoundError()
        vendor_snap = _vendor_snapshot(vendor)
        lines = list(items or [])
    if not lines:
        raise InvalidInputError("Add at least one item to the bill.")
    if territory_id is None:
        raise InvalidInputError("Pick a purchase order or start a new bill.")

    if vendor is not None:
        duplicate = Bill.all_territories.filter(
            vendor=vendor, vendor_bill_no__iexact=vendor_bill_no, status__in=LIVE_BILL_STATUSES
        ).exists()
        if duplicate:
            raise DuplicateVendorBillNumberError(vendor_bill_no)

    # Numbered with the territory's 3-letter code: say so at View & Confirm, not
    # only on Create.
    territory = Territory.objects.using("default").get(pk=territory_id)
    if not is_valid_territory_code(territory.code or ""):
        raise BillCodeNotThreeError(territory.display_name, territory.code or "")

    buyer = _buyer_snapshot(territory_id)
    tax_mode, subtotal, cgst, sgst, igst, round_off, total = (
        purchase_services._compute_tax_and_totals(
            from_state=buyer["buyer_state"],
            source_of_supply=vendor_snap["source_of_supply"],
            lines=lines,
        )
    )
    # WHEN IT IS DUE (2026-12-19): a due date typed wins (its credit days follow);
    # else credit days typed; else the order's / vendor's (in the snapshot).
    # THE CREDIT ALREADY AGREED WINS (the owner, 2026-12-19): the order's, else the
    # vendor's -- filled in like the vendor's other details. Only when neither
    # has one is what the person typed used (a due date, or days), else 0.
    vendor_snap.pop("credit_source", None)
    if vendor_snap.get("credit_days") is None:
        if due_date is not None:
            if due_date < bill_date:
                raise InvalidInputError("The due date cannot be before the bill date.")
            vendor_snap["credit_days"] = (due_date - bill_date).days
        else:
            vendor_snap["credit_days"] = credit_days or 0
    due = bill_date + datetime.timedelta(days=vendor_snap["credit_days"])
    fields = {
        "territory_id": territory_id,
        "vendor_bill_no": vendor_bill_no,
        "bill_date": bill_date,
        "due_date": due,
        "vendor": vendor,
        "purchase_order": po,
        **vendor_snap,
        **buyer,
        "tax_mode": tax_mode,
        "subtotal": subtotal,
        "cgst": cgst,
        "sgst": sgst,
        "igst": igst,
        "round_off": round_off,
        "total": total,
        "amount_paid": Decimal("0.00"),
        "balance_due": total,
        "notes": (notes or "").strip(),
    }
    return fields, [_line_amounts(line) for line in lines]


def _line_amounts(line: dict) -> dict:
    """A line as it will be stored: rate in paise, taxable / GST / total rounded."""
    qty = int(line["quantity"])
    rate = _paise(line["rate"])
    discount = Decimal(str(line.get("discount_pct") or 0))
    gst_rate = Decimal(str(line.get("gst_rate") if line.get("gst_rate") is not None else 18))
    taxable = _paise(qty * rate * (Decimal("1") - discount / Decimal("100")))
    gst = _paise(taxable * gst_rate / Decimal("100"))
    return {
        "product_id": line.get("product_id") or None,
        "item_name": (line.get("item_name") or "").strip(),
        "description": (line.get("description") or "").strip(),
        "hsn_code": (line.get("hsn_code") or "").strip(),
        "unit": (line.get("unit") or "").strip(),
        "quantity": qty,
        "rate": rate,
        "discount_pct": discount,
        "gst_rate": gst_rate,
        "taxable_amount": taxable,
        "gst_amount": gst,
        "total_amount": taxable + gst,
    }


def preview_bill(*, territory_id: uuid.UUID | None, **data) -> dict:
    """VIEW & CONFIRM: the bill as Create would save it, unsaved and unnumbered."""
    fields, lines = _work_out_bill(
        territory_id=territory_id,
        vendor_bill_no=data.get("vendor_bill_no", ""),
        bill_date=data.get("bill_date"),
        purchase_order_id=data.get("purchase_order_id"),
        vendor_id=data.get("vendor_id"),
        items=data.get("items"),
        notes=data.get("notes", ""),
        credit_days=data.get("credit_days"),
        due_date=data.get("due_date"),
    )
    vendor = fields.pop("vendor")
    po = fields.pop("purchase_order")
    return {
        **fields,
        "bill_no": "",
        "status": BillStatus.OPEN,
        "vendor_id": vendor.pk if vendor else None,
        "purchase_order_id": po.pk if po else None,
        "po_no": po.po_no if po else "",
        "items": lines,
    }


def vendor_details(vendor_id: uuid.UUID | str) -> dict[str, str]:
    """What the New Bill form shows, read only, for a picked vendor."""
    vendor = Vendor.objects.prefetch_related("contacts").filter(pk=vendor_id).first()
    if vendor is None:
        raise VendorNotFoundError()
    return {"vendor_id": str(vendor.pk), **_vendor_snapshot(vendor)}


@tenant_atomic
def create_bill(
    *,
    territory_id: uuid.UUID | None,
    actor_user_id: uuid.UUID,
    vendor_bill_no: str,
    bill_date: datetime.date | None = None,
    purchase_order_id: uuid.UUID | str | None = None,
    vendor_id: uuid.UUID | str | None = None,
    items: list[dict] | None = None,
    notes: str = "",
    files: list | None = None,
    credit_days: int | None = None,
    due_date: datetime.date | None = None,
) -> Bill:
    """Make a bill, numbered BL/<code>/<FY4>/<NNNN> -- see `_work_out_bill` for the rules."""
    fields, lines = _work_out_bill(
        territory_id=territory_id,
        vendor_bill_no=vendor_bill_no,
        bill_date=bill_date,
        purchase_order_id=purchase_order_id,
        vendor_id=vendor_id,
        items=items,
        notes=notes,
        lock=True,
        credit_days=credit_days,
        due_date=due_date,
    )
    bill = Bill.objects.create(
        created_by_user_id=actor_user_id,
        bill_no=_generate_bill_number(fields["territory_id"], fields["bill_date"]),
        status=BillStatus.OPEN,
        **fields,
    )
    _save_bill_items(bill, lines)
    # The vendor's own bill, scanned or sent as a PDF (the owner, 2026-12-18).
    _save_proofs(BillAttachment, "bill", bill, files, actor_user_id)
    # Goods nobody received yet come into stock with the bill (2026-12-23).
    inventory_services.receive_for_bill(bill=bill, actor_user_id=actor_user_id)
    return bill


@tenant_atomic
def void_bill(*, bill_id: uuid.UUID | str, actor_user_id: uuid.UUID, reason: str = "") -> Bill:
    """Cancel a bill. Refused once anything is paid against it; frees its order."""
    bill = Bill.objects.select_for_update().filter(pk=bill_id).first()
    if bill is None:
        raise BillNotFoundError()
    if bill.status == BillStatus.VOID:
        raise BillNotVoidableError("This bill is already void.")
    if bill.amount_paid > Decimal("0.00"):
        raise BillNotVoidableError("A bill with payments made against it cannot be voided.")
    bill.status = BillStatus.VOID
    bill.voided_at = timezone.now()
    bill.void_reason = (reason or "").strip()
    bill.save(update_fields=["status", "voided_at", "void_reason", "updated_at"])
    inventory_services.void_receive_of_bill(bill=bill, actor_user_id=actor_user_id)
    return bill


def cancel_purchase_order(
    *, po_id: uuid.UUID | str, actor_user_id: uuid.UUID, reason: str = ""
) -> PurchaseOrder:
    """Cancel an order from Accounts -- refused while it has a live bill (void that first)."""
    existing = live_bill_for(po_id)
    if existing is not None:
        raise ConflictError(
            code="purchase_order_billed",
            message=f"This purchase order has bill {existing.bill_no}. Void the bill first.",
        )
    return purchase_services.cancel_purchase_order(
        po_id=po_id, actor_user_id=actor_user_id, reason=reason
    )


# ---- Payments Made ----------------------------------------------------------
# Payments Received, mirrored: one payment to ONE vendor, set against one or
# more of their open bills; the amounts set against bills add up to the amount
# paid. A bill moves Open -> Partially paid -> Paid; voiding the payment puts
# every bill back.


def _territory_number(model, field: str, prefix: str, territory_id, day, error_cls) -> str:
    territory = Territory.objects.using("default").get(pk=territory_id)
    code = territory.code or ""
    if not is_valid_territory_code(code):
        raise error_cls(territory.display_name, code)
    head = f"{prefix}/{code}/{sales_services._invoice_fy(day)}/"
    return sales_services._next_in_series(model, field, head, territory_id)


def _money(value, what: str) -> Decimal:
    try:
        return _paise(value if value not in (None, "") else 0)
    except Exception as exc:
        raise InvalidInputError(f"Enter a valid {what}.") from exc


def _paid_from(paid_through: str, bank_account_id, *territories) -> BankAccount | None:
    """The bank account money went out from -- required for Bank, none for Cash."""
    if paid_through not in PaidThrough.values:
        raise InvalidInputError("Choose where the money was paid from.")
    if paid_through != PaidThrough.BANK:
        return None
    if not bank_account_id:
        raise InvalidInputError("Select the bank account the money was paid from.")
    return _bank_money_leaves(bank_account_id, *territories)


def _apply_bill_payment(bill: Bill, delta: Decimal) -> None:
    """Move a bill's paid / balance by `delta` and its status with them."""
    paid = max(_paise(bill.amount_paid + delta), Decimal("0.00"))
    balance = max(_paise(bill.total - paid), Decimal("0.00"))
    if paid == Decimal("0.00"):
        status = BillStatus.OPEN
    elif balance == Decimal("0.00"):
        status = BillStatus.PAID
    else:
        status = BillStatus.PARTIALLY_PAID
    bill.amount_paid = paid
    bill.balance_due = balance
    bill.status = status
    bill.save(update_fields=["amount_paid", "balance_due", "status", "updated_at"])


def open_bills(*, vendor_id=None, bill_id=None) -> list[Bill]:
    """What a payment can settle: the vendor's Open / Partially paid bills, oldest first.

    `bill_id` (Record payment on a bill) means that bill's vendor's.
    """
    if bill_id:
        bill = Bill.objects.filter(pk=bill_id).first()
        if bill is None:
            raise BillNotFoundError()
        if bill.vendor_id is None:
            return [bill] if bill.status in PAYABLE_BILL_STATUSES else []
        vendor_id = bill.vendor_id
    if not vendor_id:
        return []
    return list(
        Bill.objects.filter(vendor_id=vendor_id, status__in=PAYABLE_BILL_STATUSES).order_by(
            "bill_date", "created_at"
        )
    )


@tenant_atomic
def record_payment_made(
    *,
    actor_user_id: uuid.UUID,
    amount,
    allocations: list[dict],
    vendor_id: uuid.UUID | str | None = None,
    payment_date: datetime.date | None = None,
    mode: str = PaymentMode.BANK_TRANSFER,
    reference_no: str = "",
    paid_through: str = PaidThrough.BANK,
    bank_account_id: uuid.UUID | str | None = None,
    bank_charges=0,
    notes: str = "",
    proof_files: list | None = None,
) -> PaymentMade:
    """Pay a vendor against their open bills -- see the section note for the rules."""
    day = payment_date or timezone.localdate()
    amount_dec = _money(amount, "amount")
    if amount_dec <= Decimal("0.00"):
        raise InvalidInputError("The amount paid must be more than 0.")
    charges = _money(bank_charges, "bank charges")
    if charges < Decimal("0.00"):
        raise InvalidInputError("Bank charges cannot be negative.")
    if mode not in PaymentMode.values:
        raise InvalidInputError("Choose a valid payment mode.")

    if not allocations:
        raise InvalidPaymentMadeError("Set this payment against at least one open bill.")
    parsed: list[tuple[uuid.UUID, Decimal]] = []
    for row in allocations:
        if not row.get("bill_id"):
            raise InvalidPaymentMadeError("Each line needs a bill.")
        bill_uuid = uuid.UUID(str(row["bill_id"]))
        if bill_uuid in {b for b, _ in parsed}:
            raise InvalidPaymentMadeError("A bill can appear only once in a payment.")
        part = _money(row.get("amount"), "amount for each bill")
        if part <= Decimal("0.00"):
            raise InvalidPaymentMadeError("Each amount set against a bill must be more than 0.")
        parsed.append((bill_uuid, part))
    set_total = _paise(sum((a for _, a in parsed), Decimal("0.00")))
    if set_total != amount_dec:
        raise InvalidPaymentMadeError(
            f"The amounts set against bills ({set_total}) must equal the amount paid "
            f"({amount_dec}). Advances are not supported yet."
        )

    # Every bill must be in the caller's reach (404 otherwise), then locked in order.
    ids = [b for b, _ in parsed]
    if Bill.objects.filter(pk__in=ids).count() != len(ids):
        raise BillNotFoundError()
    bills = {
        b.pk: b for b in Bill.all_territories.select_for_update().filter(pk__in=ids).order_by("id")
    }
    first = bills[parsed[0][0]]
    vendor = None
    if vendor_id:
        vendor = Vendor.objects.filter(pk=vendor_id).first()
        if vendor is None:
            raise VendorNotFoundError()
    elif first.vendor_id:
        vendor = first.vendor
    for bill_uuid, part in parsed:
        bill = bills[bill_uuid]
        if bill.status not in PAYABLE_BILL_STATUSES:
            raise BillNotPayableError(bill.bill_no, BillStatus(bill.status).label)
        if part > bill.balance_due:
            raise InvalidPaymentMadeError(
                f"{part} is more than bill {bill.bill_no}'s balance due ({bill.balance_due})."
            )
        same_vendor = (
            bill.vendor_id == vendor.pk
            if vendor is not None
            else (bill.vendor_id is None and bill.vendor_name == first.vendor_name)
        )
        if not same_vendor:
            raise InvalidPaymentMadeError(f"Bill {bill.bill_no} is another vendor's.")
    bank = _paid_from(paid_through, bank_account_id, *{b.territory_id for b in bills.values()})

    payment = PaymentMade.objects.create(
        territory_id=first.territory_id,
        created_by_user_id=actor_user_id,
        payment_no=_territory_number(
            PaymentMade, "payment_no", "PM", first.territory_id, day, PaymentMadeCodeNotThreeError
        ),
        status=PaymentMadeStatus.RECORDED,
        payment_date=day,
        vendor=vendor,
        vendor_name=(
            (vendor.company_name or vendor.name) if vendor is not None else first.vendor_name
        ),
        amount=amount_dec,
        bank_charges=charges,
        mode=mode,
        reference_no=(reference_no or "").strip(),
        paid_through=paid_through,
        bank_account=bank,
        notes=(notes or "").strip(),
    )
    for bill_uuid, part in parsed:
        bill = bills[bill_uuid]
        PaymentMadeAllocation.objects.create(
            territory_id=first.territory_id,
            created_by_user_id=actor_user_id,
            payment=payment,
            bill=bill,
            amount=part,
        )
        _apply_bill_payment(bill, part)
    _save_proofs(PaymentMadeAttachment, "payment", payment, proof_files, actor_user_id)
    return payment


@tenant_atomic
def void_payment_made(
    *, payment_id: uuid.UUID | str, actor_user_id: uuid.UUID, reason: str = ""
) -> PaymentMade:
    """Void a payment: its number stays, and every bill it paid is put back."""
    payment = PaymentMade.objects.select_for_update().filter(pk=payment_id).first()
    if payment is None:
        raise NotFoundError("Payment not found.")
    if not (reason or "").strip():
        raise InvalidInputError("Say why it is voided.")
    if payment.status == PaymentMadeStatus.VOID:
        raise AlreadyVoidError("payment")
    allocations = list(
        PaymentMadeAllocation.all_territories.filter(payment=payment).order_by("bill_id")
    )
    bills = {
        b.pk: b
        for b in Bill.all_territories.select_for_update()
        .filter(pk__in=[a.bill_id for a in allocations])
        .order_by("id")
    }
    payment.status = PaymentMadeStatus.VOID
    payment.voided_at = timezone.now()
    payment.void_reason = reason.strip()
    payment.updated_by_user_id = actor_user_id
    payment.save(
        update_fields=["status", "voided_at", "void_reason", "updated_by_user_id", "updated_at"]
    )
    for alloc in allocations:
        _apply_bill_payment(bills[alloc.bill_id], -alloc.amount)
    return payment


# ---- Attached files ---------------------------------------------------------

#: The biggest proof file kept, and what it may be.
PROOF_MAX_BYTES = 10 * 1024 * 1024
PROOF_TYPES = ("application/pdf", "image/")


def _save_proofs(model, field: str, record, files, actor_user_id) -> None:
    """Keep files on a payment or bill -- PDFs and images, up to 10 MB each."""
    for f in files or []:
        name = getattr(f, "name", "") or "proof"
        size = getattr(f, "size", 0) or 0
        mime = getattr(f, "content_type", "") or ""
        if size > PROOF_MAX_BYTES:
            raise InvalidInputError(f"{name} is larger than 10 MB.")
        if not mime.startswith(PROOF_TYPES):
            raise InvalidInputError(f"{name}: attach a PDF or an image.")
        model.objects.create(
            territory_id=record.territory_id,
            created_by_user_id=actor_user_id,
            file=f,
            file_name=name[:255],
            file_size=size,
            mime_type=mime[:100],
            **{field: record},
        )


@tenant_atomic
def add_payment_made_proof(*, payment_id, files, actor_user_id) -> PaymentMade:
    """Attach proof to a recorded payment later (its panel's Upload proof)."""
    payment = PaymentMade.objects.filter(pk=payment_id).first()
    if payment is None:
        raise NotFoundError("Payment not found.")
    if payment.status == PaymentMadeStatus.VOID:
        raise AlreadyVoidError("payment")
    if not files:
        raise InvalidInputError("Choose a file to attach.")
    _save_proofs(PaymentMadeAttachment, "payment", payment, files, actor_user_id)
    return payment


@tenant_atomic
def add_bill_attachments(*, bill_id, files, actor_user_id) -> Bill:
    """Attach the vendor's bill later (its panel's Attach file) -- until it is void."""
    bill = Bill.objects.filter(pk=bill_id).first()
    if bill is None:
        raise BillNotFoundError()
    if bill.status == BillStatus.VOID:
        raise AlreadyVoidError("bill")
    if not files:
        raise InvalidInputError("Choose a file to attach.")
    _save_proofs(BillAttachment, "bill", bill, files, actor_user_id)
    return bill


@tenant_atomic
def record_payments_batch(
    *,
    actor_user_id: uuid.UUID,
    allocations: list[dict],
    payment_date: datetime.date | None = None,
    mode: str = PaymentMode.BANK_TRANSFER,
    reference_no: str = "",
    paid_through: str = PaidThrough.BANK,
    bank_account_id: uuid.UUID | str | None = None,
    notes: str = "",
) -> list[PaymentMade]:
    """
    THE PAYMENT PLANNER'S "Record payments" (the owner, 2026-12-19): the bills the
    person ticked and the amount they typed against each. ONE PAYMENT PER VENDOR,
    each through `record_payment_made()` -- the same rules as the Payments Made
    form -- all in one transaction: one refused payment saves none.
    """
    if not allocations:
        raise InvalidPaymentMadeError("Tick at least one bill to pay.")
    ids = []
    for row in allocations:
        if not row.get("bill_id"):
            raise InvalidPaymentMadeError("Each line needs a bill.")
        ids.append(uuid.UUID(str(row["bill_id"])))
    if len(set(ids)) != len(ids):
        raise InvalidPaymentMadeError("A bill can appear only once.")
    bills = {b.pk: b for b in Bill.objects.filter(pk__in=ids)}
    if len(bills) != len(ids):
        raise BillNotFoundError()

    # Grouped by vendor, in the order the person ticked them.
    groups: dict[str, list[dict]] = {}
    for row, bill_id in zip(allocations, ids, strict=True):
        bill = bills[bill_id]
        key = str(bill.vendor_id) if bill.vendor_id else f"name:{bill.vendor_name}"
        groups.setdefault(key, []).append({"bill_id": bill_id, "amount": row.get("amount")})

    payments = []
    for key, rows in groups.items():
        total = _paise(
            sum((_money(r["amount"], "amount for each bill") for r in rows), Decimal("0"))
        )
        payments.append(
            record_payment_made(
                actor_user_id=actor_user_id,
                amount=total,
                allocations=rows,
                vendor_id=None if key.startswith("name:") else key,
                payment_date=payment_date,
                mode=mode,
                reference_no=reference_no,
                paid_through=paid_through,
                bank_account_id=bank_account_id,
                notes=notes,
            )
        )
    return payments
