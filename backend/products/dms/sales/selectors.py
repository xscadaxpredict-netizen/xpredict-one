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

from shared.base_models import NOT_SET, PeopleScopeMissingError, shared_ids, visible_people

from .models import (
    PAYABLE_INVOICE_STATUSES,
    WON_ORDER_STATUSES,
    BankAccount,
    ConfirmedSite,
    Contact,
    Customer,
    Enquiry,
    EnquiryStatus,
    Followup,
    Invoice,
    Package,
    PackageItem,
    PackageStatus,
    PaymentReceived,
    ProductCatalog,
    Quotation,
    QuotationStatus,
    QuoteType,
    SalesOrder,
    SalesStatusChange,
    TechnoCommercialDocument,
)

if TYPE_CHECKING:
    from django.db.models import QuerySet


def list_confirmed_sites() -> QuerySet[ConfirmedSite]:
    """
    Live confirmed sites, newest first: made by a confirmed sales order (their
    enquiry is Closed). Techno-commercial documents pick one. (Served by the old
    Site Services' `sites/` until it was removed, 2026-12-16.)
    """
    return (
        ConfirmedSite.objects.filter(is_active=True, enquiry__status=EnquiryStatus.CLOSED)
        .select_related("enquiry__customer")
        .prefetch_related("enquiry__quotations", "sales_orders__quotation")
        .order_by("-created_at")
    )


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
            queryset=Quotation.objects.prefetch_related("items", "sales_orders")
            .order_by("-created_at"),
        ),
        Prefetch("sales_orders", queryset=SalesOrder.objects.order_by("-created_at")),
    )
    return qs.order_by("-created_at")


def visible_enquiry_ids() -> QuerySet[Enquiry]:
    """
    The ids of the enquiries the caller may see, as a SUBQUERY (both walls,
    and those shared down to them) -- for a record seen when its enquiry is (a
    quote, an order, a payout, an invoice) and for the customers' counts.

    SHARED ENQUIRIES ARE IN IT, AND THAT DOES NOT SHARE THEIR QUOTES (who-sees-
    what step 2): a deal lives at ONE territory (`home_follows`), so a quote of
    North's shared enquiry is North's too, and `Quotation.objects` shows it only
    when Quotations are shared as well -- each sub-module's sharing stands alone
    by the territory wall, not by this list. (Revert-checked 2026-12-11: limiting
    this to the caller's own area changed which quotes are seen in no case; it
    only undercounted a shared customer's enquiries.)
    """
    return Enquiry.objects.values("pk")


def get_enquiry(*, enquiry_id: uuid.UUID | str) -> Enquiry | None:
    """One enquiry of `list_enquiries()`; None when out of reach (the view 404s)."""
    return list_enquiries().filter(pk=enquiry_id).first()


def own_quotes_q() -> Q:
    """
    THE QUOTES A CALLER REACHES THROUGH THEIR OWN AREA (piece 2-0, the owner
    2026-12-09; closes Q130): the territory wall is the manager's; on top of it
    a quote is seen by ITS OWN PEOPLE -- its owner or its creator, or somebody
    above either on DMS's chart -- OR whoever sees ITS ENQUIRY (through their
    own area, `visible_enquiry_ids()`). Q() for the owner (everybody's).

    `Quotation.objects` stays the territory wall alone ON PURPOSE: the checks
    that keep a deal whole must read every quote of the deal (`whole_deal()`),
    so the people test is applied where a quote is LOOKED UP, never in the
    manager.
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


def visible_quotes_q() -> Q:
    """
    WHICH QUOTES THE CALLER MAY SEE: their own (`own_quotes_q()`) OR those
    filed at a territory above that SHARES QUOTATIONS down to them at the level
    this request needs (who-sees-what step 2, piece 2b-1) -- whoever's they
    are, and whether or not the enquiry is shared too.
    """
    own = own_quotes_q()
    if visible_people.get() is None:
        return own
    shared = shared_ids("quotation")
    return own | Q(territory_id__in=shared) if shared else own


def list_quotations() -> QuerySet[Quotation]:
    """
    Sales -> Quotations: EVERY quote the caller may see (`visible_quotes_q()`),
    with or without an enquiry, newest first. The screen reads this list now,
    not the enquiry list (2026-12-09).
    """
    return (
        Quotation.objects.filter(visible_quotes_q())
        .select_related("enquiry", "enquiry__customer", "enquiry__contact", "customer", "contact")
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
        | Q(sales_order_id__in=own_order_ids())
        | standalone
    )
    return (
        Invoice.objects.filter(visible)
        .select_related("enquiry", "sales_order", "bank_account", "company", "contact")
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
        return qs.filter(Q(company_id=company_id) | Q(contact_id=contact_id))
    if company_id:
        return qs.filter(company_id=company_id)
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
        "company", "contact", "bank_account"
    ).prefetch_related("allocations__invoice", "attachments")
    if people is not None:
        qs = qs.filter(created_by_user_id__in=people)
    return qs.order_by("-payment_date", "-created_at")


def get_payment(*, payment_id: uuid.UUID | str) -> PaymentReceived | None:
    """One payment of `list_payments()`; None when out of reach (the view 404s)."""
    return list_payments().filter(pk=payment_id).first()


def list_packages() -> QuerySet[Package]:
    """Sales -> Packaging, newest first: visible when its sales order is."""
    return (
        Package.objects.filter(
            sales_order_id__in=own_order_ids()
        )
        .select_related("sales_order", "customer")
        .prefetch_related("items")
        .order_by("-package_date", "-created_at")
    )


def get_package(*, package_id: uuid.UUID | str) -> Package | None:
    """One package of `list_packages()`; None when out of reach (the view 404s)."""
    return list_packages().filter(pk=package_id).first()


def packed_quantities_for_order(order_id: uuid.UUID | str) -> dict[uuid.UUID, int]:
    """Return {order_item_id: total_packed_qty} across non-void packages for `order_id`."""
    totals: dict[uuid.UUID, int] = {}
    rows = PackageItem.all_territories.filter(
        package__sales_order_id=order_id,
        package__status=PackageStatus.PACKED,
    ).values_list("order_item_id", "quantity")
    for item_id, qty in rows:
        totals[item_id] = totals.get(item_id, 0) + qty
    return totals


def packing_status_for_order(order: SalesOrder) -> str:
    """Computed packing summary: NOT_APPLICABLE / NOT_PACKED / PARTIALLY_PACKED / PACKED."""
    if order.order_type == QuoteType.AMC or order.status not in WON_ORDER_STATUSES:
        return "NOT_APPLICABLE"
    items = list(order.items.all())
    if not items:
        return "NOT_APPLICABLE"
    packed = packed_quantities_for_order(order.id)
    total_packed = sum(packed.values())
    if total_packed <= 0:
        return "NOT_PACKED"
    if all(packed.get(item.id, 0) >= item.quantity for item in items):
        return "PACKED"
    return "PARTIALLY_PACKED"


def list_packable_orders(*, customer_id: uuid.UUID | str | None = None) -> list[SalesOrder]:
    """Non-AMC won sales orders that still have remaining quantity to pack."""
    qs = (
        list_sales_orders()
        .filter(status__in=WON_ORDER_STATUSES)
        .exclude(order_type=QuoteType.AMC)
    )
    if customer_id:
        qs = qs.filter(Q(customer_id=customer_id) | Q(enquiry__customer_id=customer_id))
    result: list[SalesOrder] = []
    for order in qs:
        packed = packed_quantities_for_order(order.id)
        if any(item.quantity - packed.get(item.id, 0) > 0 for item in order.items.all()):
            result.append(order)
    return result


def own_orders_q() -> Q:
    """
    THE SALES ORDERS A CALLER REACHES THROUGH THEIR OWN AREA (the territory
    wall is the manager's, which -- as `Quotation.objects` -- stays the wall
    alone so a deal's checks read all of it). An order is seen by ITS OWN
    PEOPLE (owner, creator, or above either), OR whoever sees ITS ENQUIRY or
    ITS QUOTE through their own area. Q() for the owner.
    """
    people = visible_people.get()
    if people is NOT_SET:
        raise PeopleScopeMissingError(
            "Sales orders were read with nobody deciding whose records may be shown."
        )
    if people is None:
        return Q()
    return (
        Q(created_by_user_id__in=people)
        | Q(owner_user_id__in=people)
        | Q(enquiry__in=visible_enquiry_ids())
        | Q(quotation__in=Quotation.objects.own().filter(own_quotes_q()).values("pk"))
    )


def visible_orders_q() -> Q:
    """
    WHICH SALES ORDERS THE CALLER MAY SEE: their own (`own_orders_q()`) OR
    those filed at a territory above that SHARES SALES ORDERS down to them at
    the level this request needs (who-sees-what step 2, piece 2b-1).
    """
    own = own_orders_q()
    if visible_people.get() is None:
        return own
    shared = shared_ids("order")
    return own | Q(territory_id__in=shared) if shared else own


def own_order_ids() -> QuerySet[SalesOrder]:
    """
    The orders the caller sees through their own area, as a SUBQUERY -- for a
    record seen when its order is (an invoice, a package). Invoices, payments
    and packaging are NOT shared (the owner, 2026-12-11: they leave Sales), so
    a shared order does not bring them along.
    """
    return SalesOrder.objects.own().filter(own_orders_q()).values("id")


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
    """
    A document's status changes, newest first. The CALLER checks the document
    first (its view 404s otherwise); read past the walls, because a document
    shared down from a territory above keeps its history there (who-sees-what
    step 2) -- and a history row is never shared on its own.
    """
    return SalesStatusChange.all_territories.filter(document_id=document_id).order_by(
        "-created_at"
    )


def amc_site_choices(*, order: SalesOrder):
    """
    The sites an AMC order may cover: the customer's active sites (made by
    any of their enquiries' confirmed orders). Empty means a new site is made.
    """
    from .models import ConfirmedSite

    return ConfirmedSite.objects.filter(
        party_sites(order), is_active=True
    ).order_by("-created_at")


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
                "payment_ref": e.lead_fee_payment_ref,
                "paid_at": e.lead_fee_paid_at.isoformat() if e.lead_fee_paid_at else None,
                "created_at": e.created_at.isoformat() if e.created_at else None,
                "payouts": payouts_data,
            }
        )

    return results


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
    Orders tab lists drafts and voided ones too, and the count matches it.

    WHOSE (C72 piece 4, the owner, 2026-11-27): a customer is its creator's,
    seen by them and those above them on the chart (the manager). The counts
    are of the enquiries the caller may see too -- an annotation joins the
    table directly and would otherwise count a colleague's hidden enquiries.
    """
    visible = Q(enquiries__in=visible_enquiry_ids())
    return Customer.objects.prefetch_related("contacts").annotate(
        enquiry_count=Count("enquiries", filter=visible, distinct=True),
        order_count=Count("enquiries__sales_orders", filter=visible, distinct=True),
    ).order_by("name")


def get_customer_record(*, customer_id: uuid.UUID) -> Customer | None:
    """One customer of the directory, counts included; None when out of reach."""
    return list_customer_directory().filter(id=customer_id).first()
