from __future__ import annotations

import datetime
import uuid
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Q, QuerySet
from django.utils import timezone

from products.accounts.models import (
    LIVE_BILL_STATUSES,
    PAYABLE_BILL_STATUSES,
    Bill,
    BillStatus,
    CreditNote,
    CreditNoteApplicationKind,
    CreditNoteStatus,
    Invoice,
    InvoiceStatus,
    PaymentMade,
    PaymentMadeStatus,
    PaymentReceived,
    PaymentStatus,
    SalesReturn,
    SalesReturnStatus,
)
from products.accounts.receivables import selectors as receivable_selectors
from products.shared.models import BankAccount, Customer, SalesOrder, bank_accounts_at_q
from products.shared.selectors import banks as bank_selectors
from products.shared.selectors import customers as customer_selectors
from products.shared.selectors import items as item_selectors
from products.shared.selectors import purchase_orders as po_selectors
from products.shared.selectors import sales_orders as order_selectors
from products.shared.selectors import vendors as vendor_selectors
from shared.base_models import ItemPlace, item_place
from shared.exceptions import NotFoundError

list_customers = customer_selectors.list_customers
list_customer_directory = customer_selectors.list_customer_directory
get_customer_record = customer_selectors.get_customer_record
list_items = item_selectors.list_items
get_item = item_selectors.get_item
list_vendors = vendor_selectors.list_vendors
get_vendor = vendor_selectors.get_vendor
vendor_purchase_orders = vendor_selectors.vendor_purchase_orders
list_purchase_orders = po_selectors.list_purchase_orders
get_purchase_order = po_selectors.get_purchase_order


def list_sales_orders() -> QuerySet[SalesOrder]:
    """Return sales orders from the shared DMS sales ledger."""
    return order_selectors.list_sales_orders()


def list_invoices() -> QuerySet[Invoice]:
    """Return invoices from the shared DMS sales ledger."""
    return receivable_selectors.list_invoices()


def list_payments() -> QuerySet[PaymentReceived]:
    """Return payments received from the shared DMS sales ledger."""
    return receivable_selectors.list_payments()


def list_commissions():
    """Return agent commissions from the shared DMS sales ledger."""
    return receivable_selectors.list_agent_commissions()


def list_bank_accounts() -> QuerySet[BankAccount]:
    """Return organization bank accounts."""
    return bank_selectors.list_banks()


def paying_places(*territories) -> tuple:
    """
    Whose accounts a refund or a payment made may go out of (R4, the owner 2026-12-19):
    the record's own territories', and the place the person paying works at (the owner:
    the organisation), as one office may pay another's bills.
    """
    place = item_place.get()
    if isinstance(place, ItemPlace):
        payer = place.root_id if place.sees_everything else place.territory_id
        territories = (*territories, *([payer] if payer else []))
    return territories


def list_paying_banks(*territories) -> QuerySet[BankAccount]:
    """The accounts Record Payment and Record Refund offer: `paying_places`' own."""
    place = item_place.get()
    root_id = place.root_id if isinstance(place, ItemPlace) else None
    fits = Q(pk__in=[])
    for territory_id in paying_places(*territories):
        fits |= bank_accounts_at_q(territory_id, root_id)
    return BankAccount.all_territories.filter(fits, is_active=True).order_by(
        "-is_default", "bank_name"
    )


def list_sales_returns() -> QuerySet[SalesReturn]:
    """Return sales returns in the caller's visible territories."""
    return (
        SalesReturn.objects.select_related("customer", "contact", "sales_order", "invoice")
        .prefetch_related("items", "items__product", "credit_notes")
        .order_by("-return_date", "-created_at")
    )


def get_sales_return(return_id: uuid.UUID) -> SalesReturn:
    """Fetch a single sales return or raise NotFoundError."""
    sr = list_sales_returns().filter(id=return_id).first()
    if sr is None:
        raise NotFoundError("Sales return not found.")
    return sr


def list_credit_notes() -> QuerySet[CreditNote]:
    """Return credit notes in the caller's visible territories."""
    return (
        CreditNote.objects.select_related("customer", "contact", "invoice", "sales_return")
        .prefetch_related(
            "items",
            "items__product",
            "applications",
            "applications__invoice",
            "applications__bank_account",
        )
        .order_by("-credit_date", "-created_at")
    )


def get_credit_note(credit_note_id: uuid.UUID) -> CreditNote:
    """Fetch a single credit note or raise NotFoundError."""
    cn = list_credit_notes().filter(id=credit_note_id).first()
    if cn is None:
        raise NotFoundError("Credit note not found.")
    return cn


def list_bills(
    *, status: str | None = None, vendor_id: uuid.UUID | str | None = None
) -> QuerySet[Bill]:
    """Bills in the caller's visible territories, newest first."""
    qs = (
        Bill.objects.select_related("vendor", "purchase_order")
        .prefetch_related("items", "payment_allocations__payment")
        .order_by("-bill_date", "-created_at")
    )
    if status:
        qs = qs.filter(status=status)
    if vendor_id:
        qs = qs.filter(vendor_id=vendor_id)
    return qs


def payables_planner(*, vendor_id: uuid.UUID | str | None = None) -> list[dict]:
    """
    THE PAYMENT PLANNER (the owner, 2026-12-19): every bill with money still owed,
    soonest due first, with what the planner shows -- credit days, due date, days
    left, the vendor's payment priority. It decides nothing: the person picks who
    to pay and how much. Sorting other ways is done on the page.
    """
    today = timezone.localdate()
    qs = (
        Bill.objects.select_related("vendor", "purchase_order")
        .filter(status__in=PAYABLE_BILL_STATUSES, balance_due__gt=0)
        .order_by("due_date", "bill_date", "created_at")
    )
    if vendor_id:
        qs = qs.filter(vendor_id=vendor_id)
    rows = []
    for bill in qs:
        due = bill.due_date or bill.bill_date
        rows.append(
            {
                "bill_id": str(bill.pk),
                "territory_id": str(bill.territory_id),
                "bill_no": bill.bill_no,
                "vendor_bill_no": bill.vendor_bill_no,
                "vendor_id": str(bill.vendor_id) if bill.vendor_id else None,
                "vendor_name": bill.vendor_name,
                "payment_priority": (bill.vendor.payment_priority if bill.vendor else "NORMAL"),
                "po_no": bill.purchase_order.po_no if bill.purchase_order else "",
                "bill_date": bill.bill_date,
                "credit_days": bill.credit_days,
                "due_date": due,
                "days_left": (due - today).days,
                "total": bill.total,
                "amount_paid": bill.amount_paid,
                "balance_due": bill.balance_due,
                "status": bill.status,
            }
        )
    return rows


def get_bill(bill_id: uuid.UUID | str) -> Bill:
    """One bill or a 404 -- out of reach looks the same as missing."""
    bill = list_bills().filter(pk=bill_id).first()
    if bill is None:
        raise NotFoundError("Bill not found.")
    return bill


def live_bills_by_order(order_ids) -> dict:
    """Order id -> its live bill, for a page of purchase orders in one query."""
    bills = Bill.all_territories.filter(
        purchase_order_id__in=list(order_ids), status__in=LIVE_BILL_STATUSES
    ).order_by("created_at")
    return {b.purchase_order_id: b for b in bills}


def list_payments_made(
    *, status: str | None = None, vendor_id: uuid.UUID | str | None = None
) -> QuerySet[PaymentMade]:
    """Payments made in the caller's visible territories, newest first."""
    qs = PaymentMade.objects.select_related("vendor", "bank_account").prefetch_related(
        "allocations__bill", "attachments"
    )
    if status:
        qs = qs.filter(status=status)
    if vendor_id:
        qs = qs.filter(vendor_id=vendor_id)
    return qs.order_by("-payment_date", "-created_at")


def get_payment_made(payment_id: uuid.UUID | str) -> PaymentMade:
    payment = list_payments_made().filter(pk=payment_id).first()
    if payment is None:
        raise NotFoundError("Payment not found.")
    return payment


# ---- Dashboard and company statement (2026-12-16) ----------------------------
#
# THE OWNER'S ONE-PLACE VIEW: what each company was invoiced, paid, returned,
# credited and refunded, and what is still due -- for a date range. Built from
# the same scoped lists the pages read (`list_invoices()` etc.), so the dashboard
# never shows a record its page would hide. Void records count for nothing.

ZERO = Decimal("0.00")


def _party_key(party_id, name: str) -> str:
    """A company by its record; one typed by name only, by that name."""
    if party_id:
        return str(party_id)
    return "name:" + (name or "").strip().lower()


def _in_range(day, date_from, date_to) -> bool:
    if date_from and day < date_from:
        return False
    return not (date_to and day > date_to)


def _return_value(sr: SalesReturn) -> Decimal:
    """What the returned goods are worth, GST included (rounded as the credit note is)."""
    total = ZERO
    for line in sr.items.all():
        taxable = Decimal(line.quantity) * line.rate
        total += taxable + taxable * line.gst_rate / Decimal(100)
    return total.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _receivable_rows(*, date_from=None, date_to=None, customer: str | None = None):
    """The live sales-side records in range, each as (party key, name, record)."""

    def wanted(key: str, day) -> bool:
        return (customer is None or key == customer) and _in_range(day, date_from, date_to)

    invoices = [
        (k, i.buyer_name, i)
        for i in list_invoices().exclude(status=InvoiceStatus.VOID)
        if wanted(k := _party_key(i.customer_id, i.buyer_name), i.invoice_date)
    ]
    payments = [
        (k, p.customer_name or (p.customer.name if p.customer else ""), p)
        for p in list_payments().exclude(status=PaymentStatus.VOID)
        if wanted(
            k := _party_key(
                p.customer_id, p.customer_name or (p.customer.name if p.customer else "")
            ),
            p.payment_date,
        )
    ]
    notes = [
        (k, c.buyer_name, c)
        for c in list_credit_notes().exclude(status=CreditNoteStatus.VOID)
        if wanted(k := _party_key(c.customer_id, c.buyer_name), c.credit_date)
    ]
    applications = [
        (k, c.buyer_name, a)
        for c in list_credit_notes().exclude(status=CreditNoteStatus.VOID)
        for a in c.applications.all()
        if wanted(k := _party_key(c.customer_id, c.buyer_name), a.applied_date)
    ]
    returns = [
        (k, r.customer_name, r)
        for r in list_sales_returns().exclude(status=SalesReturnStatus.CANCELLED)
        if wanted(k := _party_key(r.customer_id, r.customer_name), r.return_date)
    ]
    return invoices, payments, notes, applications, returns


def accounts_dashboard(
    *,
    date_from: datetime.date | None = None,
    date_to: datetime.date | None = None,
    customer: str | None = None,
    vendor: str | None = None,
) -> dict:
    """Totals and a company-wise breakdown of receivables and payables."""
    invoices, payments, notes, applications, returns = _receivable_rows(
        date_from=date_from, date_to=date_to, customer=customer
    )
    customers: dict[str, dict] = {}

    def row(key: str, name: str, party_id) -> dict:
        r = customers.get(key)
        if r is None:
            r = customers[key] = {
                "key": key,
                "customer_id": str(party_id) if party_id else None,
                "name": name,
                "invoice_count": 0,
                "invoiced": ZERO,
                "received": ZERO,
                "credit_notes": ZERO,
                "credit_applied": ZERO,
                "refunded": ZERO,
                "returns_count": 0,
                "returns_value": ZERO,
                "due": ZERO,
                "unused_credit": ZERO,
            }
        return r

    for key, name, inv in invoices:
        r = row(key, name, inv.customer_id)
        r["invoice_count"] += 1
        r["invoiced"] += inv.total
        r["due"] += inv.balance_due
    for key, name, pay in payments:
        row(key, name, pay.customer_id)["received"] += pay.amount
    for key, name, cn in notes:
        r = row(key, name, cn.customer_id)
        r["credit_notes"] += cn.total
        if cn.status == CreditNoteStatus.OPEN:
            r["unused_credit"] += cn.balance_remaining
    for key, name, app in applications:
        r = row(key, name, app.credit_note.customer_id)
        if app.kind == CreditNoteApplicationKind.REFUND:
            r["refunded"] += app.amount
        else:
            r["credit_applied"] += app.amount
    for key, name, sr in returns:
        r = row(key, name, sr.customer_id)
        r["returns_count"] += 1
        r["returns_value"] += _return_value(sr)

    vendors: dict[str, dict] = {}

    def vrow(key: str, name: str, party_id) -> dict:
        r = vendors.get(key)
        if r is None:
            r = vendors[key] = {
                "key": key,
                "vendor_id": str(party_id) if party_id else None,
                "name": name,
                "bill_count": 0,
                "billed": ZERO,
                "paid": ZERO,
                "due": ZERO,
                # Of what is due: past its due date, and due within 7 days (2026-12-19).
                "overdue": ZERO,
                "due_week": ZERO,
            }
        return r

    def vwanted(key: str, day) -> bool:
        return (vendor is None or key == vendor) and _in_range(day, date_from, date_to)

    today = timezone.localdate()
    for bill in list_bills().exclude(status=BillStatus.VOID):
        key = _party_key(bill.vendor_id, bill.vendor_name)
        if vwanted(key, bill.bill_date):
            r = vrow(key, bill.vendor_name, bill.vendor_id)
            r["bill_count"] += 1
            r["billed"] += bill.total
            r["due"] += bill.balance_due
            if bill.balance_due > 0 and bill.due_date:
                left = (bill.due_date - today).days
                if left < 0:
                    r["overdue"] += bill.balance_due
                elif left <= 7:
                    r["due_week"] += bill.balance_due
    for pay in list_payments_made().exclude(status=PaymentMadeStatus.VOID):
        key = _party_key(pay.vendor_id, pay.vendor_name)
        if vwanted(key, pay.payment_date):
            vrow(key, pay.vendor_name, pay.vendor_id)["paid"] += pay.amount

    def total(rows, field):
        return sum((r[field] for r in rows), ZERO)

    # Agent commissions and lead fees (Dealer Payouts): paid in the range, and
    # what is payable right now (deal invoiced, not fully paid).
    commissions_paid = ZERO
    commissions_payable = ZERO
    for c in list_commissions():
        for payout in c["payouts"]:
            day = datetime.date.fromisoformat(payout["paid_at"][:10]) if payout["paid_at"] else None
            if day and _in_range(day, date_from, date_to):
                commissions_paid += Decimal(str(payout["amount"]))
        if c["status"] in ("PAYABLE", "PARTIALLY_PAID"):
            commissions_payable += Decimal(str(c["balance_amount"]))

    crow = sorted(customers.values(), key=lambda r: (-r["due"], r["name"].lower()))
    vrows = sorted(vendors.values(), key=lambda r: (-r["due"], r["name"].lower()))
    for r in crow:
        # What the company owes us after everything in range (minus = we owe them).
        r["balance"] = r["invoiced"] - r["received"] - r["credit_notes"] + r["refunded"]
    return {
        "date_from": date_from,
        "date_to": date_to,
        "receivables": {
            "invoice_count": total(crow, "invoice_count"),
            "invoiced": total(crow, "invoiced"),
            "received": total(crow, "received"),
            "due": total(crow, "due"),
            "credit_notes": total(crow, "credit_notes"),
            "credit_applied": total(crow, "credit_applied"),
            "refunded": total(crow, "refunded"),
            "unused_credit": total(crow, "unused_credit"),
            "returns_count": total(crow, "returns_count"),
            "returns_value": total(crow, "returns_value"),
            "returns_pending": sum(
                1 for _, _, sr in returns if sr.status == SalesReturnStatus.DRAFT
            ),
        },
        "payables": {
            "bill_count": total(vrows, "bill_count"),
            "billed": total(vrows, "billed"),
            "paid": total(vrows, "paid"),
            "due": total(vrows, "due"),
            "overdue": total(vrows, "overdue"),
            "due_week": total(vrows, "due_week"),
            "commissions_paid": commissions_paid.quantize(Decimal("0.01")),
            "commissions_payable": commissions_payable.quantize(Decimal("0.01")),
        },
        "customers": crow,
        "vendors": vrows,
    }


# Same-day order in a statement: what was billed, then what came against it.
_ENTRY_ORDER = {
    "invoice": 0,
    "payment": 1,
    "return": 2,
    "credit_note": 3,
    "adjustment": 4,
    "refund": 5,
}


def customer_statement(
    *,
    customer: str,
    date_from: datetime.date | None = None,
    date_to: datetime.date | None = None,
) -> dict:
    """
    A COMPANY'S PASSBOOK: every invoice (debit), payment and credit note (credit)
    and refund (debit) in date order with a running balance, from the balance
    brought forward at `date_from`. Credit applied to an invoice and goods
    returned are listed for the record but move nothing -- the credit note
    already did. Balance > 0: they owe us; < 0: we owe them.
    """
    invoices, payments, notes, applications, returns = _receivable_rows(customer=customer)
    entries: list[dict] = []

    def add(kind, day, created, ref, detail, debit=ZERO, credit=ZERO, info=None, record_id=None):
        entries.append(
            {
                "kind": kind,
                "date": day,
                "created_at": created,
                "reference": ref,
                "detail": detail,
                "debit": debit,
                "credit": credit,
                "amount": info,
                "record_id": str(record_id) if record_id else None,
            }
        )

    name = ""
    for _, n, inv in invoices:
        name = name or n
        add(
            "invoice",
            inv.invoice_date,
            inv.created_at,
            inv.invoice_no,
            "Invoice",
            debit=inv.total,
            record_id=inv.pk,
        )
    for _, n, pay in payments:
        name = name or n
        against = ", ".join(a.invoice.invoice_no for a in pay.allocations.all())
        detail = "Payment received" + (f" against {against}" if against else " (advance)")
        if pay.reference_no:
            detail += f" · Ref {pay.reference_no}"
        add(
            "payment",
            pay.payment_date,
            pay.created_at,
            pay.payment_no,
            detail,
            credit=pay.amount,
            record_id=pay.pk,
        )
    for _, n, cn in notes:
        name = name or n
        source = (
            cn.sales_return.return_no
            if cn.sales_return_id
            else (cn.invoice.invoice_no if cn.invoice_id else "")
        )
        add(
            "credit_note",
            cn.credit_date,
            cn.created_at,
            cn.credit_note_no,
            "Credit note" + (f" for {source}" if source else ""),
            credit=cn.total,
            record_id=cn.pk,
        )
    for _, _n, app in applications:
        cn_no = app.credit_note.credit_note_no
        if app.kind == CreditNoteApplicationKind.REFUND:
            how = " · ".join(
                x
                for x in (
                    app.bank_account.bank_name if app.bank_account else "Cash",
                    app.payment_mode,
                    app.reference_no,
                )
                if x
            )
            add(
                "refund",
                app.applied_date,
                app.created_at,
                cn_no,
                f"Refund paid · {how}",
                debit=app.amount,
                record_id=app.credit_note_id,
            )
        else:
            add(
                "adjustment",
                app.applied_date,
                app.created_at,
                cn_no,
                f"Credit adjusted against {app.invoice.invoice_no}",
                info=app.amount,
                record_id=app.credit_note_id,
            )
    for _, n, sr in returns:
        name = name or n
        state = "received" if sr.status == SalesReturnStatus.RECEIVED else "not yet received"
        add(
            "return",
            sr.return_date,
            sr.created_at,
            sr.return_no,
            f"Goods returned ({state})" + (f" on {sr.invoice.invoice_no}" if sr.invoice_id else ""),
            info=_return_value(sr),
            record_id=sr.pk,
        )

    entries.sort(key=lambda e: (e["date"], _ENTRY_ORDER[e["kind"]], e["created_at"]))
    opening = ZERO
    shown = []
    balance = ZERO
    for e in entries:
        moved = e["debit"] - e["credit"]
        if date_from and e["date"] < date_from:
            opening += moved
            balance = opening
            continue
        if date_to and e["date"] > date_to:
            continue
        balance += moved
        e["balance"] = balance
        del e["created_at"]
        shown.append(e)
    debits = sum((e["debit"] for e in shown), ZERO)
    credits = sum((e["credit"] for e in shown), ZERO)
    if not name and not customer.startswith("name:"):
        found = Customer.objects.filter(pk=customer).first()
        name = found.name if found else ""
    return {
        "customer": customer,
        "name": name or customer.removeprefix("name:"),
        "date_from": date_from,
        "date_to": date_to,
        "opening_balance": opening,
        "total_debit": debits,
        "total_credit": credits,
        "closing_balance": opening + debits - credits,
        "entries": shown,
    }
