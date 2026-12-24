from typing import ClassVar

from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from core.api import TenantAPIView
from core.organizations.models import Territory
from core.organizations.selectors import permissions_for
from products.dms.amc_types import offered_amc_types
from products.dms.item_places import (
    at_the_organisation,
    filing_place,
    item_root,
    picker_fit,
    record_territory,
)
from products.dms.owners import owner_choices, owner_input, territory_of, with_checked_owner
from shared.exceptions import ConflictError

from .. import selectors, services
from ..models import (
    Customer,
    Enquiry,
    Quotation,
    QuotationStatus,
    SalesOrder,
    TechnoCommercialDocument,
)
from .serializers import (
    BankAccountReadSerializer,
    BankAccountWriteSerializer,
    ContactPickerSerializer,
    CreatePackageSerializer,
    CustomerRecordSerializer,
    CustomerSerializer,
    CustomerWriteSerializer,
    EnquiryCreateSerializer,
    EnquiryReadSerializer,
    EnquiryUpdateSerializer,
    FollowupCreateSerializer,
    ItemReadSerializer,
    ItemStatusSerializer,
    ItemWriteSerializer,
    PackableOrderSerializer,
    PackageReadSerializer,
    ProductPresetReadSerializer,
    QuotationCreateSerializer,
    QuotationReadSerializer,
    ReasonSerializer,
    ReviseSerializer,
    SalesOrderConfirmSerializer,
    SalesOrderCreateSerializer,
    SalesOrderReadSerializer,
    SalesOrderWriteSerializer,
    SiteChoiceSerializer,
    StatusChangeSerializer,
    TechnoCommercialChoicesSerializer,
    TechnoCommercialDocumentReadSerializer,
    TechnoCommercialDocumentWriteSerializer,
)


class EnquiryListCreateView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.enquiry.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.enquiry.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        enquiries = selectors.list_enquiries()
        return Response(EnquiryReadSerializer(enquiries, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = EnquiryCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        # No guard here: `home_for()` answers 409 `no_home` when there is
        # nowhere to file it (`main` sent people to the old Dealers screen).
        enquiry = services.create_enquiry(
            territory_id=self.home_for(Enquiry),
            created_by_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=self.home_for(Enquiry),
            ),
        )
        # Re-fetch for full nested serialization
        enquiry_fetched = selectors.get_enquiry(enquiry_id=enquiry.id)
        return Response(EnquiryReadSerializer(enquiry_fetched).data, status=status.HTTP_201_CREATED)


class CustomerListView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.enquiry.view"]

    def get(self, request: Request, org_slug: str) -> Response:
        # The enquiry form's picker: every customer the person may see -- their
        # territory and everything below it, the same list as Sales -> Customers
        # (the owner, 2026-11-27). Was the one territory the enquiry would be
        # filed in; `create_enquiry` now takes any customer within reach.
        search = request.query_params.get("search", "").strip()
        qs = selectors.list_customers(search=search)
        return Response(CustomerSerializer(qs, many=True).data)


class CustomerDirectoryView(TenantAPIView):
    """
    Sales -> Customers (the owner, 2026-11-26). GET: every customer the person
    may see, with enquiry and order counts. POST: New Customer, filed where the
    person files new records (`home_for`).

    Separate from `CustomerListView`, the enquiry form's picker: the same
    customers, without the counts, on `dms.enquiry.view` (somebody raising an
    enquiry may not hold `dms.customer.view`).
    """

    required_permissions: ClassVar[list[str]] = ["dms.customer.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.customer.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        customers = list(selectors.list_customer_directory())
        context = company_context(self.organization, customers)
        return Response(CustomerRecordSerializer(customers, many=True, context=context).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = CustomerWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        customer = services.create_customer(
            territory_id=self.home_for(Customer),
            actor_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=self.home_for(Customer),
            ),
        )
        record = selectors.get_customer_record(customer_id=customer.id)
        context = company_context(self.organization, [record])
        return Response(
            CustomerRecordSerializer(record, context=context).data, status=status.HTTP_201_CREATED
        )


def company_context(organization, companies) -> dict:
    """
    Where each company is filed, by name (2026-11-30: the list tells two
    same-named companies apart by it). Territories live in the control plane,
    so the names are looked up once here, never per row. Filtered by
    organisation: every organisation's roots share one tree table.
    """
    ids = {company.territory_id for company in companies if company and company.territory_id}
    names = dict(
        Territory.objects.filter(organization=organization, pk__in=ids).values_list("pk", "name")
    )
    return {"territory_names": names, "organisation_name": organization.name}


class CustomerDetailView(TenantAPIView):
    """One customer: GET to read, PATCH to edit. No delete yet (the owner, 2026-11-26)."""

    required_permissions: ClassVar[list[str]] = ["dms.customer.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"PATCH": ["dms.customer.update"]}

    def get(self, request: Request, org_slug: str, pk) -> Response:
        record = selectors.get_customer_record(customer_id=pk)
        if not record:
            raise NotFound("Customer not found.")
        context = company_context(self.organization, [record])
        return Response(CustomerRecordSerializer(record, context=context).data)

    def patch(self, request: Request, org_slug: str, pk) -> Response:
        payload = CustomerWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        services.update_customer(
            customer_id=pk,
            actor_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=territory_of(Customer, pk),
            )
        )
        record = selectors.get_customer_record(customer_id=pk)
        context = company_context(self.organization, [record])
        return Response(CustomerRecordSerializer(record, context=context).data)


class ContactPickerView(TenantAPIView):
    """
    The enquiry form's contact-person picker: the people of every customer the
    person may see, each with its customer, on `dms.enquiry.view` -- somebody
    raising an enquiry may not hold `dms.customer.view`. There is no Contacts
    page any more (2026-12-01): contact persons are edited on their customer.
    """

    required_permissions: ClassVar[list[str]] = ["dms.enquiry.view"]

    def get(self, request: Request, org_slug: str) -> Response:
        search = request.query_params.get("search", "").strip()
        contacts = selectors.list_contacts(search=search)
        return Response(ContactPickerSerializer(contacts, many=True).data)


def _get_enquiry_or_404(view: TenantAPIView, request: Request, pk: str):
    # Out of either wall -- another territory, or somebody's not below you on
    # the chart -- is "not found", never "forbidden" (CLAUDE.md).
    enquiry = selectors.get_enquiry(enquiry_id=pk)
    if not enquiry:
        from rest_framework.exceptions import NotFound
        raise NotFound("Enquiry not found or access denied.")
    return enquiry


class EnquiryDetailView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.enquiry.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.enquiry.update"],
        "DELETE": ["dms.enquiry.delete"],
    }

    def get(self, request: Request, org_slug: str, pk: str) -> Response:
        enquiry = _get_enquiry_or_404(self, request, pk)
        return Response(EnquiryReadSerializer(enquiry).data)

    def patch(self, request: Request, org_slug: str, pk: str) -> Response:
        _get_enquiry_or_404(self, request, pk)
        payload = EnquiryUpdateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        enquiry = services.update_enquiry(
            enquiry_id=pk,
            actor_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=territory_of(Enquiry, pk),
            ),
        )
        enquiry_fetched = selectors.get_enquiry(enquiry_id=enquiry.id)
        return Response(EnquiryReadSerializer(enquiry_fetched).data)

    def delete(self, request: Request, org_slug: str, pk: str) -> Response:
        _get_enquiry_or_404(self, request, pk)
        services.delete_enquiry(enquiry_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class EnquiryFollowupCreateView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.enquiry.view", "dms.enquiry.add_followup"]

    def post(self, request: Request, org_slug: str, pk: str) -> Response:
        _get_enquiry_or_404(self, request, pk)
        payload = FollowupCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        enquiry = services.add_followup(
            enquiry_id=pk,
            actor_user_id=request.user.id,
            **payload.validated_data,
        )
        enquiry_fetched = selectors.get_enquiry(enquiry_id=enquiry.id)
        return Response(EnquiryReadSerializer(enquiry_fetched).data, status=status.HTTP_201_CREATED)


class EnquiryFollowupDetailView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.enquiry.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.enquiry.edit_followup"],
        "DELETE": ["dms.enquiry.delete_followup"],
    }

    def patch(self, request: Request, org_slug: str, pk: str, followup_id: str) -> Response:
        _get_enquiry_or_404(self, request, pk)
        payload = FollowupCreateSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        enquiry = services.update_followup(
            enquiry_id=pk,
            followup_id=followup_id,
            **payload.validated_data
        )
        enquiry_fetched = selectors.get_enquiry(enquiry_id=enquiry.id)
        return Response(EnquiryReadSerializer(enquiry_fetched).data)

    def delete(self, request: Request, org_slug: str, pk: str, followup_id: str) -> Response:
        _get_enquiry_or_404(self, request, pk)
        enquiry = services.delete_followup(
            enquiry_id=pk,
            followup_id=followup_id
        )
        enquiry_fetched = selectors.get_enquiry(enquiry_id=enquiry.id)
        return Response(EnquiryReadSerializer(enquiry_fetched).data)


def _quote_in_reach(pk: str | None, quote_id: str | None = None) -> None:
    """
    A quote is acted on only when the caller may see IT (piece 2-0,
    2026-12-09): its own owner or creator, somebody above either, or whoever
    sees its enquiry (`visible_quotes_q()`) -- and it must really be `pk`'s
    (None: a quote with no enquiry). A NEW quote of an enquiry needs that
    enquiry in reach. Out of reach is 404 (CLAUDE.md).
    """
    if quote_id is not None:
        if not (
            Quotation.objects.filter(selectors.visible_quotes_q())
            .filter(id=quote_id, enquiry_id=pk)
            .exists()
        ):
            raise NotFound("Quotation not found or access denied.")
    elif pk is not None and not selectors.get_enquiry(enquiry_id=pk):
        raise NotFound("Enquiry not found or access denied.")


def _quote_data(quote_id) -> dict:
    """One quote, read in full, as the screens show it."""
    quote = (
        Quotation.objects.select_related("customer")
        .prefetch_related("items", "sales_orders", "payouts")
        .get(pk=quote_id)
    )
    return QuotationReadSerializer(quote).data


def _after_quote_action(pk: str | None, quote_id) -> Response:
    """
    What a quote action answers: the enquiry, refreshed, for a quote made from
    one the caller may see; otherwise the quote itself -- one with no enquiry,
    or one the caller reaches as its own owner without seeing its enquiry
    (piece 2-0).
    """
    if pk is not None:
        enquiry = selectors.get_enquiry(enquiry_id=pk)
        if enquiry is not None:
            return Response(EnquiryReadSerializer(enquiry).data)
    return Response(_quote_data(quote_id))


class EnquiryQuotationListCreateView(TenantAPIView):
    """
    Save a quote. Under `enquiries/<pk>/quotations/`: a quote made from that
    enquiry. Under `quotations/` (2026-12-02): a quote with NO enquiry, for the
    customer the form names (`customer_id`).
    """

    required_permissions: ClassVar[list[str]] = ["dms.quotation.view"]
    # Create unless it names a quote: then update instead (checked in `post`).
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": []}

    def post(self, request: Request, org_slug: str, pk: str | None = None) -> Response:
        # The quote form saves a new quote here, or over one it names.
        existing_quote_id = request.query_params.get("quote_id")
        _quote_in_reach(pk, existing_quote_id)

        # ONE ENDPOINT, THREE ACTS (`permissions/0029`): a new quote is CREATE;
        # saving over one is UPDATE (it was checked as create before); and a
        # quote BECOMING sent -- new, or a draft -- rather than saved as a
        # draft is SEND. Editing a quote already sent keeps it sent: update only.
        # Checked before the form is validated: a refusal is a 403, not a 400.
        was = None
        if existing_quote_id:
            self.require_permissions("dms.quotation.update")
            was = (
                Quotation.objects.filter(id=existing_quote_id)
                .values_list("status", flat=True)
                .first()
            )
        else:
            self.require_permissions("dms.quotation.create")
        payload = QuotationCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        if (
            payload.validated_data.get("status") == QuotationStatus.SENT
            and was in (None, QuotationStatus.DRAFT)
        ):
            self.require_permissions("dms.quotation.send")

        quote = services.save_quotation(
            enquiry_id=pk,
            actor_user_id=request.user.id,
            quote_data=with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=(
                    territory_of(Quotation, existing_quote_id)
                    or territory_of(Enquiry, pk)
                    or territory_of(Customer, payload.validated_data.get("customer_id"))
                ),
            ),
            existing_quote_id=existing_quote_id,
        )
        response = _after_quote_action(pk, quote.id)
        response.status_code = status.HTTP_200_OK if existing_quote_id else status.HTTP_201_CREATED
        return response


class QuotationListCreateView(EnquiryQuotationListCreateView):
    """
    `quotations/` -- Sales -> Quotations. GET lists EVERY quote the caller may
    see, with or without an enquiry (piece 2-0, 2026-12-09; it listed only the
    quotes with none before); POST saves a quote with no enquiry (the parent).
    """

    def get(self, request: Request, org_slug: str) -> Response:
        quotes = selectors.list_quotations()
        return Response(QuotationReadSerializer(quotes, many=True).data)


class EnquiryQuotationDetailView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.quotation.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"DELETE": ["dms.quotation.delete"]}

    def delete(
        self, request: Request, org_slug: str, quote_id: str, pk: str | None = None
    ) -> Response:
        _quote_in_reach(pk, quote_id)
        services.delete_quotation(
            enquiry_id=pk,
            quote_id=quote_id,
            actor_user_id=request.user.id,
            # `?confirm=true` says the user has seen what depends on this quote.
            confirmed=request.query_params.get("confirm") == "true",
        )
        enquiry = selectors.get_enquiry(enquiry_id=pk) if pk is not None else None
        if enquiry is not None:
            return Response(EnquiryReadSerializer(enquiry).data)
        return Response(status=status.HTTP_204_NO_CONTENT)


class EnquiryQuotationDependenciesView(TenantAPIView):
    """What deleting a quotation would affect, for the confirmation dialog."""

    required_permissions: ClassVar[list[str]] = ["dms.quotation.view"]

    def get(
        self, request: Request, org_slug: str, quote_id: str, pk: str | None = None
    ) -> Response:
        _quote_in_reach(pk, quote_id)
        return Response(services.quotation_dependencies(enquiry_id=pk, quote_id=quote_id))


class QuotationRejectView(TenantAPIView):
    """The customer turned a sent quote down (2026-11-28)."""

    required_permissions: ClassVar[list[str]] = ["dms.quotation.view", "dms.quotation.reject"]

    def post(
        self, request: Request, org_slug: str, quote_id: str, pk: str | None = None
    ) -> Response:
        _quote_in_reach(pk, quote_id)
        payload = ReasonSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.reject_quotation(
            enquiry_id=pk,
            quote_id=quote_id,
            actor_user_id=request.user.id,
            reason=payload.validated_data["reason"],
        )
        return _after_quote_action(pk, quote_id)


class QuotationReviseView(TenantAPIView):
    """
    REVISE a sent or rejected quote (2026-11-30): a new draft version, the old
    one kept as Revised. Changing a sent quote is editing it, so `update`.
    Answers with the new draft, which the screen opens to edit.
    """

    required_permissions: ClassVar[list[str]] = ["dms.quotation.view", "dms.quotation.update"]

    def post(
        self, request: Request, org_slug: str, quote_id: str, pk: str | None = None
    ) -> Response:
        _quote_in_reach(pk, quote_id)
        payload = ReviseSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        revision = services.revise_quotation(
            enquiry_id=pk,
            quote_id=quote_id,
            actor_user_id=request.user.id,
            reason=payload.validated_data["reason"],
        )
        return Response(_quote_data(revision.pk), status=status.HTTP_201_CREATED)


class QuotationReopenView(TenantAPIView):
    """Mark a rejected quote as sent again -- sending it, so `send`."""

    required_permissions: ClassVar[list[str]] = ["dms.quotation.view", "dms.quotation.send"]

    def post(
        self, request: Request, org_slug: str, quote_id: str, pk: str | None = None
    ) -> Response:
        _quote_in_reach(pk, quote_id)
        services.reopen_quotation(enquiry_id=pk, quote_id=quote_id, actor_user_id=request.user.id)
        return _after_quote_action(pk, quote_id)


class QuotationConvertView(TenantAPIView):
    """CONVERT TO SALES ORDER: a draft order from a sent quote."""

    required_permissions: ClassVar[list[str]] = ["dms.quotation.view", "dms.order.create"]

    def post(
        self, request: Request, org_slug: str, quote_id: str, pk: str | None = None
    ) -> Response:
        _quote_in_reach(pk, quote_id)
        # A quote with no enquiry makes an order with none (2026-12-02, step B).
        order = services.create_sales_order(
            enquiry_id=pk,
            quote_id=quote_id,
            actor_user_id=request.user.id,
            confirm=_may_confirm(self),
        )
        return Response(
            SalesOrderReadSerializer(selectors.get_sales_order(order_id=order.id)).data,
            status=status.HTTP_201_CREATED,
        )


def _may_confirm(view) -> bool:
    """
    NO DRAFT STEP (the owner, 2026-12-15): an order made by somebody who may
    confirm one is confirmed as it is made; a sales representative's (create
    only) waits as a draft for a manager's Confirm.
    """
    return "dms.order.confirm" in permissions_for(view.membership)


def _get_order_or_404(order_id: str):
    # Out of either wall (its enquiry's) is "not found", never "forbidden".
    order = selectors.get_sales_order(order_id=order_id)
    if not order:
        raise NotFound("Sales order not found or access denied.")
    return order


class SalesOrderListView(TenantAPIView):
    """
    Sales -> Sales Orders. GET the list; POST a DIRECT order (2026-12-02), with
    no quote and no enquiry -- an order from a quote is made by converting it.
    """

    required_permissions: ClassVar[list[str]] = ["dms.order.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.order.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(SalesOrderReadSerializer(selectors.list_sales_orders(), many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = SalesOrderCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data =with_checked_owner(
            self.organization,
            payload.validated_data,
            territory_id=territory_of(Customer, payload.validated_data.get("customer_id")),
        )
        order = services.create_direct_sales_order(
            customer_id=data.pop("customer_id"),
            contact_id=data.pop("contact_id"),
            order_type=data.pop("type"),
            actor_user_id=request.user.id,
            confirm=_may_confirm(self),
            **data,
        )
        return Response(
            SalesOrderReadSerializer(selectors.get_sales_order(order_id=order.id)).data,
            status=status.HTTP_201_CREATED,
        )


class SalesOrderDetailView(TenantAPIView):
    """One order: read; a draft's Edit (PATCH) and Delete."""

    required_permissions: ClassVar[list[str]] = ["dms.order.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.order.update"],
        "DELETE": ["dms.order.delete"],
    }

    def get(self, request: Request, org_slug: str, order_id: str) -> Response:
        order = _get_order_or_404(order_id)
        data = SalesOrderReadSerializer(order).data
        data["history"] = StatusChangeSerializer(
            selectors.status_history(document_id=order.id), many=True
        ).data
        return Response(data)

    def patch(self, request: Request, org_slug: str, order_id: str) -> Response:
        _get_order_or_404(order_id)
        payload = SalesOrderWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.update_sales_order(
            order_id=order_id,
            actor_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=territory_of(SalesOrder, order_id),
            )
        )
        return Response(SalesOrderReadSerializer(selectors.get_sales_order(order_id=order_id)).data)

    def delete(self, request: Request, org_slug: str, order_id: str) -> Response:
        _get_order_or_404(order_id)
        services.delete_sales_order(order_id=order_id, actor_user_id=request.user.id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SalesOrderConfirmView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.order.view", "dms.order.confirm"]

    def post(self, request: Request, org_slug: str, order_id: str) -> Response:
        _get_order_or_404(order_id)
        payload = SalesOrderConfirmSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.confirm_sales_order(
            order_id=order_id,
            actor_user_id=request.user.id,
            site_id=payload.validated_data["site_id"],
        )
        return Response(SalesOrderReadSerializer(selectors.get_sales_order(order_id=order_id)).data)


class SalesOrderVoidView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.order.view", "dms.order.void"]

    def post(self, request: Request, org_slug: str, order_id: str) -> Response:
        _get_order_or_404(order_id)
        payload = ReasonSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.void_sales_order(
            order_id=order_id,
            actor_user_id=request.user.id,
            reason=payload.validated_data["reason"],
            confirmed=payload.validated_data["confirm"],
        )
        return Response(SalesOrderReadSerializer(selectors.get_sales_order(order_id=order_id)).data)


# ---------------------------------------------------------------------------
# Invoices (2026-11-30): review (preview, nothing saved) -> Create -> Void
# ---------------------------------------------------------------------------


class SalesOrderSiteChoicesView(TenantAPIView):
    """The customer's sites an AMC order may cover (for Confirm's picker)."""

    required_permissions: ClassVar[list[str]] = ["dms.order.view", "dms.order.confirm"]

    def get(self, request: Request, org_slug: str, order_id: str) -> Response:
        order = _get_order_or_404(order_id)
        sites = [
            {
                "id": site.id,
                "oc_number": site.oc_number,
                "site_name": site.site_name,
                "address": site.address,
            }
            for site in selectors.amc_site_choices(order=order)
        ]
        return Response(SiteChoiceSerializer(sites, many=True).data)


class _BankAccountView(TenantAPIView):
    """Masters -> Bank Accounts: each territory's own (R4, the owner 2026-12-19)."""

    def out(self, banks, *, many: bool = False):
        rows = list(banks) if many else [banks]
        names = dict(
            Territory.objects.of(self.organization)
            .filter(pk__in={b.territory_id for b in rows if b.territory_id})
            .values_list("pk", "name")
        )
        context = {"territory_names": names, "organisation_name": self.organization.name}
        data = BankAccountReadSerializer(rows, many=True, context=context).data
        return data if many else data[0]


class BankAccountListView(_BankAccountView):
    """
    GET: the accounts of the territory the person works at (the owner: every
    one). `?territory=<id>`: those of the territory a record is filed at, for
    the quote, invoice and payment forms. POST: a new one; `territory` is the
    owner's to choose.
    """

    # Read by the quote form's bank picker as well as Masters -> Bank Accounts,
    # so reading stays on the enquiry's view (like the item picker).
    required_permissions: ClassVar[list[str]] = ["dms.enquiry.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.bank_account.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        asked = request.query_params.get("territory")
        if asked:
            banks = selectors.list_banks_at(
                territory_id=record_territory(self.organization, asked), root_id=item_root()
            )
        else:
            banks = selectors.list_banks()
        return Response(self.out(banks, many=True))

    def post(self, request: Request, org_slug: str) -> Response:
        payload = BankAccountWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        bank = services.create_bank_account(
            territory_id=filing_place(
                self, request, data.pop("territory", None), what="a bank account"
            ),
            actor_user_id=request.user.id,
            **data,
        )
        return Response(self.out(bank), status=status.HTTP_201_CREATED)


class BankAccountDetailView(_BankAccountView):
    required_permissions: ClassVar[list[str]] = ["dms.bank_account.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.bank_account.update"],
        "DELETE": ["dms.bank_account.delete"],
    }

    def patch(self, request: Request, org_slug: str, pk: str) -> Response:
        payload = BankAccountWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("territory", None)  # fixed once made
        bank = services.update_bank_account(bank_id=pk, actor_user_id=request.user.id, **data)
        return Response(self.out(bank))

    def delete(self, request: Request, org_slug: str, pk: str) -> Response:
        services.delete_bank_account(bank_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AmcTypeChoicesView(TenantAPIView):
    """
    The AMC types an AMC quotation or sales order may name (Q123, the owner
    2026-12-19): `?territory=<id>`, the territory the record is filed at -- its
    own active types and the organisation's shared ones. No territory (no
    customer picked yet): none.

    Read by whoever may open the quote or order form, so not on
    `dms.amc_type.view`, which is Masters -> AMC Types.
    """

    required_any_permission: ClassVar[list[str]] = [
        "dms.enquiry.view",
        "dms.quotation.view",
        "dms.order.view",
    ]
    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        asked = request.query_params.get("territory")
        if not asked:
            return Response([])
        types = offered_amc_types(record_territory(self.organization, asked))
        return Response([{"id": str(t.id), "name": t.name} for t in types])


class ProductPresetListView(TenantAPIView):
    """
    The quote form's item picker: active items the person may see, on
    `dms.enquiry.view` (quoting needs no Items permission). Read only: items
    are added and edited in DMS -> Items (`ItemListCreateView`, 2026-11-27).
    """

    required_permissions: ClassVar[list[str]] = ["dms.enquiry.view"]

    def get(self, request: Request, org_slug: str) -> Response:
        products = selectors.list_products()
        # R3: `?territory=<id>` -- only items that fit a record filed there.
        fits = picker_fit(self.organization, request)
        if fits is not None:
            products = products.filter(fits)
        return Response(
            ProductPresetReadSerializer(products, many=True, context={"request": request}).data
        )


class _ItemView(TenantAPIView):
    """What every Items endpoint needs: who is organisation-level, and names."""

    parser_classes: ClassVar[list] = [MultiPartParser, FormParser, JSONParser]

    def organisation_level(self, request: Request) -> bool:
        # Filing at the top of DMS's tree is being organisation-level (the
        # owner, an organisation admin, anyone placed at the root).
        return at_the_organisation(request)

    def item_context(self, request: Request, items) -> dict:
        ids = {item.territory_id for item in items if item.territory_id}
        names = dict(
            Territory.objects.filter(organization=self.organization, pk__in=ids).values_list(
                "pk", "name"
            )
        )
        return {
            "request": request,
            "territory_names": names,
            "organisation_name": self.organization.name,
            "organisation_level": self.organisation_level(request),
        }

    def respond(self, request: Request, item_id, *, status_code=status.HTTP_200_OK) -> Response:
        item = selectors.get_item(item_id=item_id)
        if item is None:
            raise NotFound("Item not found.")
        context = self.item_context(request, [item])
        return Response(ItemReadSerializer(item, context=context).data, status=status_code)


class ItemListCreateView(_ItemView):
    """
    DMS -> Items (the owner, 2026-11-27). GET: every item the person may see.
    POST: New Item -- filed at the organisation when the person is
    organisation-level (company-wide, Public: Read), else at their territory.
    """

    required_permissions: ClassVar[list[str]] = ["dms.item.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.item.create"]}

    def get(self, request: Request, org_slug: str) -> Response:
        items = list(selectors.list_items())
        context = self.item_context(request, items)
        return Response(ItemReadSerializer(items, many=True, context=context).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = ItemWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("remove_image", None)
        item = services.create_item(
            territory_id=filing_place(self, request, data.pop("territory", None), what="an item"),
            actor_user_id=request.user.id,
            **data,
        )
        return self.respond(request, item.id, status_code=status.HTTP_201_CREATED)


class ItemDetailView(_ItemView):
    """One item: GET to read, PATCH to edit (`dms.item.update`). No delete."""

    required_permissions: ClassVar[list[str]] = ["dms.item.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"PATCH": ["dms.item.update"]}

    def get(self, request: Request, org_slug: str, pk) -> Response:
        return self.respond(request, pk)

    def patch(self, request: Request, org_slug: str, pk) -> Response:
        payload = ItemWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("territory", None)  # fixed once made (R3)
        services.update_item(
            item_id=pk,
            actor_user_id=request.user.id,
            organisation_level=self.organisation_level(request),
            **data,
        )
        return self.respond(request, pk)


class ItemStatusView(_ItemView):
    """Mark inactive / active again (`dms.item.deactivate`)."""

    required_permissions: ClassVar[list[str]] = ["dms.item.view", "dms.item.deactivate"]

    def post(self, request: Request, org_slug: str, pk) -> Response:
        payload = ItemStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.set_item_active(
            item_id=pk,
            actor_user_id=request.user.id,
            organisation_level=self.organisation_level(request),
            active=payload.validated_data["active"],
        )
        return self.respond(request, pk)


class TechnoCommercialChoicesView(TenantAPIView):
    """GET: the customers and quotations a document can be uploaded to."""

    # Nothing on its own: uploading a document or editing one opens it.
    required_permissions: ClassVar[list[str]] = []
    required_any_permission: ClassVar[list[str]] = [
        "dms.techno_commercial.create",
        "dms.techno_commercial.update",
    ]

    def get(self, request: Request, org_slug: str) -> Response:
        customers, quotations = selectors.techno_commercial_choices()
        return Response(
            TechnoCommercialChoicesSerializer(
                {"customers": customers, "quotations": quotations}
            ).data
        )


class TechnoCommercialDocumentListCreateView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.techno_commercial.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": ["dms.techno_commercial.create"]
    }
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser, JSONParser]

    def get(self, request: Request, org_slug: str) -> Response:
        search = request.query_params.get("search")
        documents = selectors.list_techno_commercial_documents(
            actor_user_id=request.user.id,
            is_manager_or_admin=self.is_manager_or_admin,
            search=search,
        )
        return Response(TechnoCommercialDocumentReadSerializer(documents, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = TechnoCommercialDocumentWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        file = request.FILES.get("file") or payload.validated_data.get("file")
        if not file:
            return Response(
                {"file": ["This field is required."]}, status=status.HTTP_400_BAD_REQUEST
            )

        attached = {
            "customer_id": payload.validated_data.get("customer"),
            "quotation_id": payload.validated_data.get("quotation"),
        }
        home = services.techno_commercial_home(**attached) or request.territory_id
        doc = services.create_techno_commercial_document(
            territory_id=home,
            created_by_user_id=request.user.id,
            file=file,
            title=payload.validated_data["title"],
            notes=payload.validated_data.get("notes", ""),
            **attached,
            **owner_input(self.organization, dict(payload.validated_data), territory_id=home),
        )
        doc_fetched = selectors.get_techno_commercial_document(
            document_id=doc.id,
            actor_user_id=request.user.id,
            is_manager_or_admin=self.is_manager_or_admin,
        )
        return Response(
            TechnoCommercialDocumentReadSerializer(doc_fetched).data, status=status.HTTP_201_CREATED
        )


class TechnoCommercialDocumentDetailView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.techno_commercial.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": ["dms.techno_commercial.update"],
        # Its own permission (`permissions/0029`): it was `quotation.update`
        # plus `is_manager_or_admin`, which the built-in roles' grants copied.
        "DELETE": ["dms.techno_commercial.delete"],
    }
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser, JSONParser]

    def get(self, request: Request, org_slug: str, pk: str) -> Response:
        doc = selectors.get_techno_commercial_document(
            document_id=pk,
            actor_user_id=request.user.id,
            is_manager_or_admin=self.is_manager_or_admin,
        )
        if not doc:
            raise NotFound("Techno-commercial document not found.")
        return Response(TechnoCommercialDocumentReadSerializer(doc).data)

    def patch(self, request: Request, org_slug: str, pk: str) -> Response:
        payload = TechnoCommercialDocumentWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)

        file = request.FILES.get("file")
        # Moved to another customer, it is filed where that one is.
        home = services.techno_commercial_home(
            customer_id=payload.validated_data.get("customer"),
            quotation_id=payload.validated_data.get("quotation"),
        ) or territory_of(TechnoCommercialDocument, pk)
        updates = with_checked_owner(self.organization, payload.validated_data, territory_id=home)
        if file:
            updates["file"] = file
        if "customer" in updates:
            updates["customer_id"] = updates.pop("customer")
        if "quotation" in updates:
            updates["quotation_id"] = updates.pop("quotation")

        doc = services.update_techno_commercial_document(
            document_id=pk,
            actor_user_id=request.user.id,
            is_manager_or_admin=self.is_manager_or_admin,
            **updates,
        )
        doc_fetched = selectors.get_techno_commercial_document(
            document_id=doc.id,
            actor_user_id=request.user.id,
            is_manager_or_admin=self.is_manager_or_admin,
        )
        return Response(TechnoCommercialDocumentReadSerializer(doc_fetched).data)

    def delete(self, request: Request, org_slug: str, pk: str) -> Response:
        services.delete_techno_commercial_document(
            document_id=pk,
            actor_user_id=request.user.id,
            is_manager_or_admin=self.is_manager_or_admin,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class CurrentDealerProfileView(TenantAPIView):
    """
    Returns the current business unit (dealership) profile for the requesting user,
    or organization fallback if the user is org-scoped.
    """

    required_permissions: ClassVar[list[str]] = ["dms.enquiry.view"]

    def get(self, request: Request, org_slug: str) -> Response:
        from core.organizations.models import Territory

        territory_id = request.territory_id
        if territory_id:
            unit = Territory.objects.using("default").filter(id=territory_id).first()
            if unit:
                address_parts = [p for p in [unit.city, unit.state, unit.postal_code] if p]
                return Response(
                    {
                        "id": str(unit.id),
                        "company_name": unit.name,
                        "address": ", ".join(address_parts),
                        "city": unit.city or "",
                        "state": unit.state or "",
                        "postal_code": unit.postal_code or "",
                        "contact_person": unit.contact_person or "",
                        "email": unit.email or "",
                        "phone": unit.phone or "",
                        "gstin": unit.gstin or "",
                        "pan": unit.pan or "",
                        "is_dealer": True,
                    }
                )

        return Response(
            {
                "id": None,
                "company_name": self.organization.name,
                "address": "",
                "city": "",
                "state": "",
                "postal_code": "",
                "contact_person": "",
                "email": "",
                "phone": "",
                "gstin": "",
                "pan": "",
                "is_dealer": False,
            }
        )


class SalesOwnerChoicesView(TenantAPIView):
    """
    GET: who a Sales form's OWNER picker offers (the owner, 2026-12-09) -- the
    people who can see the record's territory, by name. For anybody who may make or change a
    Sales record. The owner is one of the record's people in the people test.
    """

    # Nothing required on its own: any one of the Sales writes below opens it.
    required_permissions: ClassVar[list[str]] = []
    required_any_permission: ClassVar[list[str]] = [
        "dms.customer.create",
        "dms.customer.update",
        "dms.enquiry.create",
        "dms.enquiry.update",
        "dms.quotation.create",
        "dms.quotation.update",
        "dms.order.create",
        "dms.order.update",
        "dms.techno_commercial.create",
        "dms.techno_commercial.update",
    ]

    def get(self, request: Request, org_slug: str) -> Response:
        # WHO MAY OWN IT (2026-12-09): people who can see the record's territory
        # -- the one it is filed at (`territory_id`: an existing record's, or its
        # parent's), else where a new one of yours would be filed. Unsure where
        # (several places, none chosen): every DMS person; the save checks.
        territory_id = request.query_params.get("territory_id") or None
        if territory_id is None:
            try:
                territory_id = self.home_for(Enquiry)
            except ConflictError:
                territory_id = None
        return Response(owner_choices(self.organization, territory_id))


def _get_package_or_404(package_id: str):
    package = selectors.get_package(package_id=package_id)
    if not package:
        raise NotFound("Package not found.")
    return package


class PackableOrdersView(TenantAPIView):
    """Non-AMC won sales orders with remaining quantities to pack."""

    required_permissions: ClassVar[list[str]] = ["dms.order.view"]

    def get(self, request: Request, org_slug: str) -> Response:
        orders = selectors.list_packable_orders(
            customer_id=request.query_params.get("customer_id") or None,
        )
        return Response(PackableOrderSerializer(orders, many=True).data)


class PackageListView(TenantAPIView):
    """Sales -> Packaging; POST creates a new package slip from a sales order."""

    required_permissions: ClassVar[list[str]] = ["dms.order.view"]
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": ["dms.order.confirm"]}

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(PackageReadSerializer(selectors.list_packages(), many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = CreatePackageSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        package = services.create_package(
            actor_user_id=request.user.id,
            **payload.validated_data,
        )
        fresh = selectors.get_package(package_id=package.id) or package
        return Response(PackageReadSerializer(fresh).data, status=status.HTTP_201_CREATED)


class PackageDetailView(TenantAPIView):
    """One package slip."""

    required_permissions: ClassVar[list[str]] = ["dms.order.view"]

    def get(self, request: Request, org_slug: str, package_id: str) -> Response:
        package = _get_package_or_404(package_id)
        return Response(PackageReadSerializer(package).data)


class PackageVoidView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = ["dms.order.view", "dms.order.confirm"]

    def post(self, request: Request, org_slug: str, package_id: str) -> Response:
        _get_package_or_404(package_id)
        payload = ReasonSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.void_package(
            package_id=package_id,
            actor_user_id=request.user.id,
            reason=payload.validated_data["reason"],
        )
        fresh = _get_package_or_404(package_id)
        return Response(PackageReadSerializer(fresh).data)
