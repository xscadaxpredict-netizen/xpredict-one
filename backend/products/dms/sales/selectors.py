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

from django.db.models import Prefetch, Q, QuerySet

from products.dms.sales.models import (
    Enquiry,
    Followup,
    Quotation,
    QuotationStatus,
    TechnoCommercialDocument,
)
from products.shared.models import WON_ORDER_STATUSES, Customer, QuoteType, SalesOrder
from shared.base_models import NOT_SET, PeopleScopeMissingError, visible_people


def list_enquiries() -> QuerySet[Enquiry]:
    """
    Enquiries the caller may see, newest first, with their quotes and order.

    BOTH WALLS ARE THE MANAGER'S (`PeopleScopedManager`): filed inside the
    caller's territories AND created by (or assigned to) them or somebody
    below them on DMS's chart -- peers too when their position shares (C72
    piece 4). This replaced the stopgap that showed a person without
    `dms.enquiry.close` / `dms.order.confirm` only their own enquiries.

    Its quotes and orders come nested for the enquiry's own panel; the
    Quotations screen reads `list_quotations()` (2026-12-09), where a quote is
    also seen by its own owner and creator.
    """
    # The customer's contacts too: the enquiry shows its contact, else the first.
    qs = Enquiry.objects.select_related("customer", "contact").prefetch_related(
        "customer__contacts",
        Prefetch("followups", queryset=Followup.objects.order_by("-created_at")),
        Prefetch(
            "quotations",
            queryset=Quotation.objects.select_related("bank_account")
            .prefetch_related("items", "sales_orders")
            .order_by("-created_at"),
        ),
        Prefetch("sales_orders", queryset=SalesOrder.objects.order_by("-created_at")),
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


def visible_quotes_q() -> Q:
    """
    WHICH QUOTES THE CALLER MAY SEE (who-sees-what step 2, piece 2-0, the owner
    2026-12-09; closes Q130). The territory wall is the manager's; on top of it
    a quote is seen by:

    - ITS OWN PEOPLE -- its owner or its creator, or somebody above either on
      DMS's chart (`visible_people`, as `PeopleScopedManager` does); or
    - whoever may see ITS ENQUIRY (a quote of an enquiry, as always).

    Before this, a quote made from an enquiry was seen ONLY through its
    enquiry, so handing it to an owner who could not see the enquiry did not
    let them open it. `Quotation.objects` stays the territory wall alone ON
    PURPOSE: the checks that keep a deal whole (one live order per enquiry,
    revision numbers, the enquiry's status) must read every quote of the deal,
    not only the caller's -- so the people test is applied where a quote is
    LOOKED UP, never in the manager.
    """
    people = visible_people.get()
    if people is NOT_SET:
        raise PeopleScopeMissingError(
            "Quotes were read with nobody deciding whose records may be shown."
        )
    if people is None:
        return Q()
    return (
        Q(created_by_user_id__in=people)
        | Q(owner_user_id__in=people)
        | Q(enquiry__in=visible_enquiry_ids())
    )


def list_quotations() -> QuerySet[Quotation]:
    """
    Sales -> Quotations: EVERY quote the caller may see (`visible_quotes_q()`),
    with or without an enquiry, newest first. The screen reads this list now,
    not the enquiry list (2026-12-09).
    """
    return (
        Quotation.objects.filter(visible_quotes_q())
        .select_related(
            "enquiry",
            "enquiry__customer",
            "enquiry__contact",
            "customer",
            "contact",
            "bank_account",
        )
        .prefetch_related(
            "items", "sales_orders", "payouts__attachments", "enquiry__customer__contacts"
        )
        .order_by("-created_at")
    )


def get_quotation(*, quote_id: uuid.UUID | str) -> Quotation | None:
    """One quote of `list_quotations()`; None when out of reach (the view 404s)."""
    return list_quotations().filter(pk=quote_id).first()


def list_quotes_without_enquiry() -> QuerySet[Quotation]:
    """The quotes made with NO enquiry (2026-12-02) the caller may see."""
    return list_quotations().filter(enquiry__isnull=True)


def get_quote_without_enquiry(*, quote_id: uuid.UUID | str) -> Quotation | None:
    """One quote of `list_quotes_without_enquiry()`; None when out of reach (404)."""
    return list_quotes_without_enquiry().filter(pk=quote_id).first()


def confirmed_amc_quotes(*, site_id: uuid.UUID) -> QuerySet[Quotation]:
    """
    The AMC quotes whose sales orders are confirmed on this site, latest
    contract first -- Site Services' "does this site have an AMC?" (it books
    visits under them). Public, so Site Services need not know how orders are
    stored.
    """
    return (
        Quotation.objects.filter(
            quote_type=QuoteType.AMC,
            status=QuotationStatus.CONFIRMED,
            sales_orders__site_id=site_id,
            sales_orders__status__in=WON_ORDER_STATUSES,
        )
        .order_by("-sales_orders__amc_start")
        .distinct()
    )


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
            | Q(customer__name__icontains=search)
            | Q(site_name__icontains=search)
            | Q(quote_number__icontains=search)
        )
    return qs.select_related("customer").order_by("-created_at")


def get_techno_commercial_document(
    *,
    document_id: uuid.UUID | str,
    actor_user_id: uuid.UUID | None = None,
    is_manager_or_admin: bool = True,
) -> TechnoCommercialDocument | None:
    return (
        TechnoCommercialDocument.objects.filter(pk=document_id).select_related("customer").first()
    )


def techno_commercial_choices() -> tuple[QuerySet[Customer], QuerySet[Quotation]]:
    """
    Who a document may be for (the owner, 2026-12-24): the customers the caller may see, and
    the quotations, newest first -- each quotation once, its latest version.
    """
    quotations = (
        Quotation.objects.filter(visible_quotes_q())
        .exclude(status=QuotationStatus.REVISED)
        .select_related("customer")
        .order_by("-created_at")
    )
    return Customer.objects.order_by("name"), quotations
