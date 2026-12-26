"""
Reading customers and contact persons.
"""

from __future__ import annotations

import uuid

from django.db.models import Count, OuterRef, Q, QuerySet, Subquery
from django.db.models.functions import Coalesce

from products.dms.sales.selectors import visible_enquiry_ids
from products.shared.models import Contact, Customer, SalesOrder
from products.shared.selectors.sales_orders import visible_orders_q


def list_customers(*, search: str = "") -> QuerySet[Customer]:
    """Dealer-scoped list of customers."""
    qs = Customer.objects.prefetch_related("contacts").order_by("name")
    if search:
        qs = qs.filter(name__icontains=search)
    return qs


def list_contacts(*, search: str = "") -> QuerySet[Contact]:
    """
    The enquiry form's contact-person picker (2026-12-01): the people of every
    customer the person may see -- a contact person is seen with its customer --
    each with its customer, primaries first.
    """
    qs = (
        Contact.objects.select_related("customer")
        .filter(customer__in=Customer.objects.all())
        .order_by("first_name", "last_name")
    )
    if search:
        qs = qs.filter(
            Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(customer__name__icontains=search)
        )
    return qs


def list_customer_directory() -> QuerySet[Customer]:
    """
    Every customer the caller may see (the territory wall applies through the
    manager), for Sales -> Customers, with how many enquiries and sales orders
    point at each. Sales orders of ANY status (2026-11-30): the panel's Sales
    Orders tab lists drafts and voided ones too, and the count matches it -- so
    it counts what that tab lists (`visible_orders_q()`), a direct order too, and
    only orders the open app shows (2026-12-24).

    WHOSE (C72 piece 4, the owner, 2026-11-27): a customer is its creator's,
    seen by them and those above them on the chart (the manager). The counts
    are of the enquiries the caller may see too -- an annotation joins the
    table directly and would otherwise count a colleague's hidden enquiries.
    """
    visible = Q(enquiries__in=visible_enquiry_ids())
    orders = (
        SalesOrder.objects.filter(visible_orders_q(), customer=OuterRef("pk"))
        .order_by()
        .values("customer")
        .annotate(number=Count("pk"))
        .values("number")
    )
    return Customer.objects.prefetch_related("contacts").annotate(
        enquiry_count=Count("enquiries", filter=visible, distinct=True),
        order_count=Coalesce(Subquery(orders), 0),
    ).order_by("name")


def get_customer_record(*, customer_id: uuid.UUID) -> Customer | None:
    """One customer of the directory, counts included; None when out of reach."""
    return list_customer_directory().filter(id=customer_id).first()
