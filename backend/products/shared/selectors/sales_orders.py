"""
Reading sales orders, their history and the customer's sites.
"""

from __future__ import annotations

import uuid

from django.db.models import Q, QuerySet

from products.dms.sales.models import Enquiry, Quotation
from products.dms.sales.selectors import visible_enquiry_ids, visible_quotes_q
from products.shared.models import LIVE_ORDER_STATUSES, ConfirmedSite, SalesOrder, SalesStatusChange
from products.shared.source import seen_here_q
from shared.base_models import NOT_SET, PeopleScopeMissingError, visible_people, whole_deal


def live_order(*, enquiry: Enquiry | None = None, quote: Quotation | None = None):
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


def list_sales_orders() -> QuerySet[SalesOrder]:
    """
    Sales -> Sales Orders: every order whose enquiry the caller may see (both
    walls come from the enquiry) -- or, for an order with no enquiry
    (2026-12-02), whose quote they may see -- newest first, with lines and quote.
    """
    return (
        SalesOrder.objects.filter(visible_orders_q())
        .select_related("enquiry", "customer", "quotation", "site")
        .prefetch_related("items", "invoices")
        .order_by("-created_at")
    )


def visible_orders_q() -> Q:
    """
    WHICH SALES ORDERS THE CALLER MAY SEE (the territory wall is the manager's,
    which -- as `Quotation.objects` -- stays the wall alone so a deal's checks
    read all of it). An order is seen by:

    - ITS OWN PEOPLE -- its owner or creator, or somebody above either; or
    - whoever may see ITS ENQUIRY; or
    - whoever may see ITS QUOTE (`visible_quotes_q()`).

    Piece 2-0 (2026-12-09): before it, an order of an enquiry was seen only
    through that enquiry, whoever owned the order.

    IN THE APPS THAT SHOW IT (2026-12-24): one made in another app is not here
    (`products/shared/source.py`), except where every app's are worked on.
    """
    here = seen_here_q(SalesOrder)
    people = visible_people.get()
    if people is NOT_SET:
        raise PeopleScopeMissingError(
            "Sales orders were read with nobody deciding whose records may be shown."
        )
    if people is None:
        return here
    return here & (
        Q(created_by_user_id__in=people)
        | Q(owner_user_id__in=people)
        | Q(enquiry__in=visible_enquiry_ids())
        | Q(quotation__in=Quotation.objects.filter(visible_quotes_q()).values("pk"))
    )


def party_sites(record: Enquiry | SalesOrder) -> Q:
    """
    THE SITES OF WHOEVER AN ENQUIRY (or a sales order) IS FOR: its customer's
    (2026-12-01: every enquiry has one; every order too, 2026-12-02) -- the
    sites an AMC order may cover.
    """
    return Q(enquiry__customer_id=record.customer_id)


def get_sales_order(*, order_id: uuid.UUID | str) -> SalesOrder | None:
    """One order of `list_sales_orders()`; None when out of reach (the view 404s)."""
    return list_sales_orders().filter(pk=order_id).first()


def status_history(*, document_id: uuid.UUID) -> QuerySet[SalesStatusChange]:
    """A document's status changes, newest first (its enquiry is already checked)."""
    return SalesStatusChange.objects.filter(document_id=document_id).order_by("-created_at")


def amc_site_choices(*, order: SalesOrder):
    """
    The sites an AMC order may cover: the customer's active sites (made by
    any of their enquiries' confirmed orders). Empty means a new site is made.
    """

    return ConfirmedSite.objects.filter(
        party_sites(order), is_active=True
    ).order_by("-created_at")
