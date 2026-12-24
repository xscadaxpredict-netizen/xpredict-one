"""
Reading invoices, payments received and commissions.
"""

from __future__ import annotations

import uuid

from django.db.models import Q, QuerySet

from products.accounts.models import (
    LIVE_INVOICE_STATUSES,
    PAYABLE_INVOICE_STATUSES,
    Invoice,
    PaymentReceived,
)
from products.dms.sales.models import Enquiry, Quotation, QuotationStatus
from products.dms.sales.selectors import visible_enquiry_ids, visible_quotes_q
from products.shared.models import SalesOrder
from products.shared.selectors.sales_orders import visible_orders_q
from shared.base_models import NOT_SET, PeopleScopeMissingError, visible_people


def live_invoice(order: SalesOrder) -> Invoice | None:
    """The order's issued invoice, if any (one per order)."""
    return Invoice.all_territories.filter(
        sales_order=order, status__in=LIVE_INVOICE_STATUSES
    ).first()


def list_invoices() -> QuerySet[Invoice]:
    """
    Sales -> Invoices (2026-11-30), newest first: an ORDER'S invoice is seen
    when its order/enquiry is; a STANDALONE one by both territory and people.
    """
    people = visible_people.get()
    if people is NOT_SET:
        raise PeopleScopeMissingError("Invoices were listed with nobody deciding whose.")
    standalone = Q(enquiry__isnull=True, sales_order__isnull=True)
    if people is not None:
        standalone &= Q(created_by_user_id__in=people)
    visible = (
        Q(enquiry__in=visible_enquiry_ids())
        | Q(sales_order_id__in=SalesOrder.objects.filter(visible_orders_q()).values("id"))
        | standalone
    )
    return (
        Invoice.objects.filter(visible)
        .select_related("enquiry", "sales_order", "bank_account", "customer", "contact")
        .prefetch_related("items")
        .order_by("-created_at")
    )


def get_invoice(*, invoice_id: uuid.UUID | str) -> Invoice | None:
    """One invoice of `list_invoices()`; None when out of reach (the view 404s)."""
    return list_invoices().filter(pk=invoice_id).first()


def list_open_invoices(
    *,
    company_id: uuid.UUID | str | None = None,
    contact_id: uuid.UUID | str | None = None,
    invoice_id: uuid.UUID | str | None = None,
) -> QuerySet[Invoice]:
    """Payable invoices (Sent / Partially paid with balance > 0) for Record Payment."""
    qs = list_invoices().filter(status__in=PAYABLE_INVOICE_STATUSES, balance_due__gt=0)
    if invoice_id:
        return qs.filter(pk=invoice_id)
    if company_id and contact_id:
        return qs.filter(Q(customer_id=company_id) | Q(contact_id=contact_id))
    if company_id:
        return qs.filter(customer_id=company_id)
    if contact_id:
        return qs.filter(contact_id=contact_id)
    return qs


def list_payments() -> QuerySet[PaymentReceived]:
    """
    Sales -> Payments Received, newest first: scoped by territory (via
    `PaymentReceived.objects`) and by the people test on `created_by_user_id`.
    """
    people = visible_people.get()
    if people is NOT_SET:
        raise PeopleScopeMissingError("Payments were listed with nobody deciding whose.")
    qs = PaymentReceived.objects.select_related(
        "customer", "contact", "bank_account"
    ).prefetch_related("allocations__invoice", "attachments")
    if people is not None:
        qs = qs.filter(created_by_user_id__in=people)
    return qs.order_by("-payment_date", "-created_at")


def get_payment(*, payment_id: uuid.UUID | str) -> PaymentReceived | None:
    """One payment of `list_payments()`; None when out of reach (the view 404s)."""
    return list_payments().filter(pk=payment_id).first()


def _last_payment(payouts) -> dict:
    """The latest payout's reference and date (they are listed latest first); blank when unpaid."""
    last = next(iter(payouts), None)
    return {
        "payment_ref": last.payment_ref if last else "",
        "paid_at": last.paid_at.isoformat() if last else None,
    }


def list_agent_commissions(
    *, territory_id: uuid.UUID | None = None, is_org_admin: bool = False
) -> list[dict]:
    """
    Returns list of all pending / payable / partially paid / paid agent commissions and lead fees.
    """
    # The quotes the caller may see (`visible_quotes_q()`: its own people, or
    # its enquiry's); `Quotation.objects` is the territory wall alone.
    quotes_qs = (
        Quotation.objects.filter(commission_amount__gt=0)
        .filter(visible_quotes_q())
        # An earlier version of a revised quote owes nothing: its revision
        # carries the commission (2026-11-30).
        .exclude(status=QuotationStatus.REVISED)
        .select_related("enquiry__customer")
        .prefetch_related("payouts__attachments")
        .order_by("-created_at")
    )
    enquiries_qs = (
        Enquiry.objects.filter(lead_fee__gt=0)
        .select_related("customer")
        .prefetch_related("lead_fee_payouts__attachments")
        .order_by("-created_at")
    )

    results = []
    for q in quotes_qs:
        # A LOST deal owes nothing: a rejected quote's commission is left off,
        # unless something was already paid on it (2026-12-16).
        if q.status == QuotationStatus.REJECTED and not q.payouts.all():
            continue
        payouts_data = []
        total_paid = 0.0
        for p in q.payouts.all():
            p_amount = float(p.amount)
            total_paid += p_amount
            payouts_data.append(
                {
                    "id": str(p.id),
                    "amount": p_amount,
                    "payment_ref": p.payment_ref,
                    "paid_at": p.paid_at.isoformat() if p.paid_at else None,
                    "notes": p.notes,
                    "attachments": [
                        {
                            "id": str(att.id),
                            "file_url": att.file.url if att.file else "",
                            "file_name": att.file_name
                            or (att.file.name.split("/")[-1] if att.file else ""),
                            "file_size": att.file_size,
                        }
                        for att in p.attachments.all()
                    ],
                }
            )

        total_amount = float(q.commission_amount)
        balance = max(0.0, total_amount - total_paid)

        results.append(
            {
                "type": "COMMISSION",
                "id": f"comm-{q.id}",
                "reference_id": str(q.id),
                "enquiry_id": str(q.enquiry_id) if q.enquiry_id else "",
                "deal_title": q.title or q.quote_no,
                "quote_no": q.quote_no,
                "customer_name": q.to_company_name
                or (q.enquiry.party_name if q.enquiry else ""),
                "agent_id": str(q.agent_id) if q.agent_id else None,
                "agent_name": q.agent_name,
                "amount": total_amount,
                "paid_amount": total_paid,
                "balance_amount": balance,
                "rate": float(q.commission_rate),
                "commission_type": q.commission_type,
                "status": q.commission_status,
                **_last_payment(q.payouts.all()),
                "created_at": q.created_at.isoformat() if q.created_at else None,
                "payouts": payouts_data,
            }
        )

    for e in enquiries_qs:
        payouts_data = []
        total_paid = 0.0
        for p in e.lead_fee_payouts.all():
            p_amount = float(p.amount)
            total_paid += p_amount
            payouts_data.append(
                {
                    "id": str(p.id),
                    "amount": p_amount,
                    "payment_ref": p.payment_ref,
                    "paid_at": p.paid_at.isoformat() if p.paid_at else None,
                    "notes": p.notes,
                    "attachments": [
                        {
                            "id": str(att.id),
                            "file_url": att.file.url if att.file else "",
                            "file_name": att.file_name
                            or (att.file.name.split("/")[-1] if att.file else ""),
                            "file_size": att.file_size,
                        }
                        for att in p.attachments.all()
                    ],
                }
            )

        total_amount = float(e.lead_fee)
        balance = max(0.0, total_amount - total_paid)

        results.append(
            {
                "type": "LEAD_FEE",
                "id": f"lead-{e.id}",
                "reference_id": str(e.id),
                "enquiry_id": str(e.id),
                "deal_title": f"Lead Fee: {e.party_name}",
                "quote_no": "-",
                "customer_name": e.party_name,
                "agent_id": str(e.agent_id) if e.agent_id else None,
                "agent_name": e.agent_name,
                "amount": total_amount,
                "paid_amount": total_paid,
                "balance_amount": balance,
                "rate": 0,
                "commission_type": "FIXED",
                "status": e.lead_fee_status,
                **_last_payment(e.lead_fee_payouts.all()),
                "created_at": e.created_at.isoformat() if e.created_at else None,
                "payouts": payouts_data,
            }
        )

    return results
