"""
Read logic for Sales.

Queries live here rather than in views, so a list endpoint, an export and a
dashboard tile all share one definition of "the enquiries this user may see".

Unit scoping is NOT applied by hand here. `Enquiry` inherits `TerritoryScopedModel`,
whose default manager filters by the `allowed_territories` contextvar --- so
`Enquiry.objects` is already scoped to the caller's dealer. Use
`Enquiry.all_territories` only for deliberate fleet-wide reporting, and justify it.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from django.db.models import Count, Prefetch, Q

from .models import (
    BankAccount,
    Customer,
    Enquiry,
    Followup,
    ProductCatalog,
    Quotation,
    TechnoCommercialDocument,
)

if TYPE_CHECKING:
    from django.db.models import QuerySet


def list_enquiries() -> QuerySet[Enquiry]:
    """
    Enquiries the caller may see, newest first, with their quotes and order.

    BOTH WALLS ARE THE MANAGER'S (`PeopleScopedManager`): filed inside the
    caller's territories AND created by (or assigned to) them or somebody
    below them on DMS's chart -- peers too when their position shares (C72
    piece 4). This replaced the stopgap that showed a person without
    `dms.enquiry.close` / `dms.order.confirm` only their own enquiries.

    The Quotations, Confirmed Orders and Commissions screens are built from
    this list, so a quote and an order are seen exactly when their enquiry is.
    """
    # Its order too: a quote's order is its enquiry's (`Quotation.order`).
    qs = Enquiry.objects.select_related("customer", "confirmed_site").prefetch_related(
        Prefetch("followups", queryset=Followup.objects.order_by("-created_at")),
        Prefetch(
            "quotations",
            queryset=Quotation.objects.prefetch_related("items")
            .order_by("-created_at"),
        )
    )
    return qs.order_by("-created_at")


def visible_enquiry_ids() -> QuerySet[Enquiry]:
    """
    The ids of the enquiries the caller may see, as a SUBQUERY (both walls).
    For a record that is seen when its enquiry is -- a quote, an order, a
    payout -- and is read without going through `list_enquiries()`.
    """
    return Enquiry.objects.values("pk")


def get_enquiry(*, enquiry_id: uuid.UUID | str) -> Enquiry | None:
    """One enquiry of `list_enquiries()`; None when out of reach (the view 404s)."""
    return list_enquiries().filter(pk=enquiry_id).first()


def list_banks(
    *, is_org_admin: bool = False, territory_id: uuid.UUID | str | None = None
) -> QuerySet[BankAccount]:
    """
    Bank accounts.
    If org_admin: by default returns Organization HQ bank accounts (territory_id IS NULL),
    or a specific unit if requested.
    If dealer: strictly returns that dealer's local bank accounts.
    """
    if is_org_admin:
        if territory_id:
            return BankAccount.all_territories.filter(
                territory_id=territory_id, is_active=True
            ).order_by("-is_default")
        return BankAccount.all_territories.filter(
            territory_id__isnull=True, is_active=True
        ).order_by("-is_default")
    return BankAccount.objects.filter(is_active=True).order_by("-is_default")


def list_products() -> QuerySet[ProductCatalog]:
    """
    The quote form's item picker: active items with Sales information switched
    on, that the person may see. A purchase-only item is never quoted.
    """
    return ProductCatalog.objects.filter(is_active=True, is_sellable=True).order_by("name")


def list_items() -> QuerySet[ProductCatalog]:
    """
    DMS -> Items: every item the person may see -- the organisation's (Public:
    Read) and their part of the tree's (`ProductCatalogManager`) -- active or
    not, with how many quote lines use each.
    """
    return (
        ProductCatalog.objects.annotate(
            quote_count=Count("quotation_items__quotation", distinct=True)
        )
        .order_by("name")
    )


def get_item(*, item_id: uuid.UUID) -> ProductCatalog | None:
    return list_items().filter(id=item_id).first()


def list_techno_commercial_documents(
    *,
    actor_user_id: uuid.UUID | None = None,
    is_manager_or_admin: bool = True,
    search: str | None = None,
) -> QuerySet[TechnoCommercialDocument]:
    """
    Techno-commercial documents for the dealer, newest first.
    """
    qs = TechnoCommercialDocument.objects.all()
    if search:
        search = search.strip()
        qs = qs.filter(
            Q(title__icontains=search)
            | Q(file_name__icontains=search)
            | Q(notes__icontains=search)
            | Q(site_name__icontains=search)
            | Q(quote_number__icontains=search)
        )
    return qs.select_related("site", "quotation").order_by("-created_at")


def get_techno_commercial_document(
    *,
    document_id: uuid.UUID | str,
    actor_user_id: uuid.UUID | None = None,
    is_manager_or_admin: bool = True,
) -> TechnoCommercialDocument | None:
    return TechnoCommercialDocument.objects.filter(pk=document_id).first()


def list_agent_commissions(
    *, territory_id: uuid.UUID | None = None, is_org_admin: bool = False
) -> list[dict]:
    """
    Returns list of all pending / payable / partially paid / paid agent commissions and lead fees.
    """
    # A QUOTE IS SEEN WHEN ITS ENQUIRY IS (C72 piece 4): `Quotation.objects` is
    # the territory wall only -- Site Services reads quotes through it -- so the
    # people test comes from the enquiry's manager here.
    quotes_qs = (
        Quotation.objects.filter(commission_amount__gt=0, enquiry__in=visible_enquiry_ids())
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
                or (q.enquiry.customer.name if q.enquiry else ""),
                "agent_id": str(q.agent_id) if q.agent_id else None,
                "agent_name": q.agent_name,
                "amount": total_amount,
                "paid_amount": total_paid,
                "balance_amount": balance,
                "rate": float(q.commission_rate),
                "commission_type": q.commission_type,
                "status": q.commission_status,
                "payment_ref": q.commission_payment_ref,
                "paid_at": q.commission_paid_at.isoformat() if q.commission_paid_at else None,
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
                "deal_title": f"Lead Fee: {e.customer.name}",
                "quote_no": "-",
                "customer_name": e.customer.name,
                "agent_id": str(e.agent_id) if e.agent_id else None,
                "agent_name": e.agent_name,
                "amount": total_amount,
                "paid_amount": total_paid,
                "balance_amount": balance,
                "rate": 0,
                "commission_type": "FIXED",
                "status": e.lead_fee_status,
                "payment_ref": e.lead_fee_payment_ref,
                "paid_at": e.lead_fee_paid_at.isoformat() if e.lead_fee_paid_at else None,
                "created_at": e.created_at.isoformat() if e.created_at else None,
                "payouts": payouts_data,
            }
        )

    return results


def list_customers(*, search: str = "") -> QuerySet[Customer]:
    """Dealer-scoped list of customers."""
    qs = Customer.objects.all().order_by("name")
    if search:
        qs = qs.filter(name__icontains=search)
    return qs


def list_customer_directory() -> QuerySet[Customer]:
    """
    Every customer the caller may see (the territory wall applies through the
    manager), for Sales -> Customers, with how many enquiries and confirmed
    orders point at each.

    WHOSE (C72 piece 4, the owner, 2026-11-27): a customer is its creator's,
    seen by them and those above them on the chart (the manager). The counts
    are of the enquiries the caller may see too -- an annotation joins the
    table directly and would otherwise count a colleague's hidden enquiries.
    """
    visible = Q(enquiries__in=visible_enquiry_ids())
    return Customer.objects.annotate(
        enquiry_count=Count("enquiries", filter=visible, distinct=True),
        # An order is its enquiry's (one-to-one; the order links nothing else).
        order_count=Count("enquiries__confirmed_site", filter=visible, distinct=True),
    ).order_by("name")


def get_customer_record(*, customer_id: uuid.UUID) -> Customer | None:
    """One customer of the directory, counts included; None when out of reach."""
    return list_customer_directory().filter(id=customer_id).first()
