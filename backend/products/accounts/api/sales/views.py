"""
ACCOUNTS' OWN VIEWS for Invoices, Payments Received, Sales Orders, Commissions and
Bank Accounts (the owner, 2026-12-17: "DMS is DMS, Accounts is Accounts").

Invoices, Payments Received and Commissions are Accounts' only -- DMS no longer
serves them. Sales Orders and Bank Accounts are in both apps, each with its own
views. The TABLES and business rules stay single (`products.dms.sales` services /
selectors); these views are Accounts' own, on `AccountsBaseView`, so Accounts'
roles and permissions will fall on them. Permissions are not built yet: each view
declares empty `required_permissions` / `method_permissions`, the slots for
Accounts' own codes.
"""

from __future__ import annotations

import json
from typing import ClassVar

from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from core.api import TenantAPIView
from core.organizations.selectors import permissions_for
from products.accounts import selectors as accounts_selectors
from products.accounts import services as accounts_services
from products.accounts.api.sales.serializers import (
    BankAccountReadSerializer,
    BankAccountWriteSerializer,
    ContactPickerSerializer,
    InvoiceChoicesSerializer,
    InvoiceReadSerializer,
    PaymentAttachmentReadSerializer,
    PaymentReceivedReadSerializer,
    ReasonSerializer,
    RecordPaymentSerializer,
    SalesOrderConfirmSerializer,
    SalesOrderCreateSerializer,
    SalesOrderReadSerializer,
    SalesOrderWriteSerializer,
    SiteChoiceSerializer,
    StatusChangeSerializer,
)
from products.accounts.api.views import AccountsBaseView
from products.accounts.models import Invoice, PaymentReceived
from products.accounts.receivables import selectors as receivable_selectors
from products.accounts.receivables import services as receivable_services
from products.shared.item_places import filing_place, item_root, record_territory
from products.shared.models import Customer, SalesOrder
from products.shared.owners import territory_of, with_checked_owner
from products.shared.selectors import banks as bank_selectors
from products.shared.selectors import customers as customer_selectors
from products.shared.selectors import sales_orders as order_selectors
from products.shared.selectors.amc_types import offered_amc_types
from products.shared.services import banks as bank_services
from products.shared.services import sales_orders as order_services


def _may_confirm(view) -> bool:
    """
    NO DRAFT STEP (the owner, 2026-12-15): an order made by somebody who may
    confirm one is confirmed as it is made; a sales representative's (create
    only) waits as a draft for a manager's Confirm.
    """
    return "dms.order.confirm" in permissions_for(view.membership)


def _get_order_or_404(order_id: str):
    # Out of either wall (its enquiry's) is "not found", never "forbidden".
    order = order_selectors.get_sales_order(order_id=order_id)
    if not order:
        raise NotFound("Sales order not found or access denied.")
    return order


class AccountsSalesOrderListView(AccountsBaseView):
    """
    Sales -> Sales Orders. GET the list; POST a DIRECT order (2026-12-02), with
    no quote and no enquiry -- an order from a quote is made by converting it.
    """

    required_permissions: ClassVar[list[str]] = []
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": []}

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(
            SalesOrderReadSerializer(order_selectors.list_sales_orders(), many=True).data
        )

    def post(self, request: Request, org_slug: str) -> Response:
        payload = SalesOrderCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = with_checked_owner(
            self.organization,
            payload.validated_data,
            territory_id=territory_of(Customer, payload.validated_data.get("customer_id")),
        )
        order = order_services.create_direct_sales_order(
            customer_id=data.pop("customer_id"),
            contact_id=data.pop("contact_id"),
            order_type=data.pop("type"),
            actor_user_id=request.user.id,
            confirm=_may_confirm(self),
            **data,
        )
        return Response(
            SalesOrderReadSerializer(order_selectors.get_sales_order(order_id=order.id)).data,
            status=status.HTTP_201_CREATED,
        )


class AccountsSalesOrderDetailView(AccountsBaseView):
    """One order: read; a draft's Edit (PATCH) and Delete."""

    required_permissions: ClassVar[list[str]] = []
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": [],
        "DELETE": [],
    }

    def get(self, request: Request, org_slug: str, order_id: str) -> Response:
        order = _get_order_or_404(order_id)
        data = SalesOrderReadSerializer(order).data
        data["history"] = StatusChangeSerializer(
            order_selectors.status_history(document_id=order.id), many=True
        ).data
        return Response(data)

    def patch(self, request: Request, org_slug: str, order_id: str) -> Response:
        _get_order_or_404(order_id)
        payload = SalesOrderWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        order_services.update_sales_order(
            order_id=order_id,
            actor_user_id=request.user.id,
            **with_checked_owner(
                self.organization,
                payload.validated_data,
                territory_id=territory_of(SalesOrder, order_id),
            ),
        )
        return Response(
            SalesOrderReadSerializer(order_selectors.get_sales_order(order_id=order_id)).data
        )

    def delete(self, request: Request, org_slug: str, order_id: str) -> Response:
        _get_order_or_404(order_id)
        order_services.delete_sales_order(order_id=order_id, actor_user_id=request.user.id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AccountsSalesOrderConfirmView(AccountsBaseView):
    required_permissions: ClassVar[list[str]] = []

    def post(self, request: Request, org_slug: str, order_id: str) -> Response:
        _get_order_or_404(order_id)
        payload = SalesOrderConfirmSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        order_services.confirm_sales_order(
            order_id=order_id,
            actor_user_id=request.user.id,
            site_id=payload.validated_data["site_id"],
        )
        return Response(
            SalesOrderReadSerializer(order_selectors.get_sales_order(order_id=order_id)).data
        )


class AccountsSalesOrderVoidView(AccountsBaseView):
    required_permissions: ClassVar[list[str]] = []

    def post(self, request: Request, org_slug: str, order_id: str) -> Response:
        _get_order_or_404(order_id)
        payload = ReasonSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        order_services.void_sales_order(
            order_id=order_id,
            actor_user_id=request.user.id,
            reason=payload.validated_data["reason"],
            confirmed=payload.validated_data["confirm"],
        )
        return Response(
            SalesOrderReadSerializer(order_selectors.get_sales_order(order_id=order_id)).data
        )


def _get_invoice_or_404(invoice_id: str):
    # Out of reach (its enquiry's walls, or its company's) is "not found".
    invoice = receivable_selectors.get_invoice(invoice_id=invoice_id)
    if not invoice:
        raise NotFound("Invoice not found or access denied.")
    return invoice


def _invoice_data(invoice_id) -> dict:
    return InvoiceReadSerializer(receivable_selectors.get_invoice(invoice_id=invoice_id)).data


def _invoice_choices(view: TenantAPIView, data: dict) -> dict:
    """
    The page's choices plus WHERE THE INVOICE IS FILED: an order's at its
    enquiry's territory (the service takes it from there, once the order is
    found in reach); a standalone one where this person files records.
    """
    if data.get("order_id"):
        _get_order_or_404(data["order_id"])
        return data
    return {**data, "territory_id": view.home_for(Invoice)}


class AccountsInvoiceListView(AccountsBaseView):
    """Sales -> Invoices; POST is Create invoice (from an order, or standalone)."""

    required_permissions: ClassVar[list[str]] = []
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": []}

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(InvoiceReadSerializer(receivable_selectors.list_invoices(), many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = InvoiceChoicesSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        invoice = accounts_services.create_invoice(
            actor_user_id=request.user.id, **_invoice_choices(self, payload.validated_data)
        )
        return Response(_invoice_data(invoice.id), status=status.HTTP_201_CREATED)


class AccountsInvoicePreviewView(AccountsBaseView):
    """
    THE REVIEW PAGE (2026-11-30): the whole invoice as Create would save it --
    seller, buyer, place of supply, lines, tax, totals -- with NOTHING SAVED,
    and `missing`: what Create still needs (`territory_code`, `seller_gstin`,
    `place_of_supply`). POST because it takes the page's choices, not because
    it changes anything; it needs `create`, as only somebody who may create one
    reviews one.
    """

    required_permissions: ClassVar[list[str]] = []

    def post(self, request: Request, org_slug: str) -> Response:
        payload = InvoiceChoicesSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        invoice, items = receivable_services.prepare_invoice(
            **_invoice_choices(self, payload.validated_data)
        )
        data = InvoiceReadSerializer(invoice, context={"items": items}).data
        data["missing"] = receivable_services.missing_for_invoice(invoice)
        return Response(data)


class AccountsInvoiceDetailView(AccountsBaseView):
    """One invoice. Never edited or deleted: a tax invoice is a legal document."""

    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str, invoice_id: str) -> Response:
        invoice = _get_invoice_or_404(invoice_id)
        return Response(InvoiceReadSerializer(invoice).data)


class AccountsInvoiceVoidView(AccountsBaseView):
    required_permissions: ClassVar[list[str]] = []

    def post(self, request: Request, org_slug: str, invoice_id: str) -> Response:
        _get_invoice_or_404(invoice_id)
        payload = ReasonSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        accounts_services.void_invoice(
            invoice_id=invoice_id,
            actor_user_id=request.user.id,
            reason=payload.validated_data["reason"],
        )
        return Response(_invoice_data(invoice_id))


class AccountsSalesOrderSiteChoicesView(AccountsBaseView):
    """The customer's sites an AMC order may cover (for Confirm's picker)."""

    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str, order_id: str) -> Response:
        order = _get_order_or_404(order_id)
        sites = [
            {
                "id": site.id,
                "oc_number": site.oc_number,
                "site_name": site.site_name,
                "address": site.address,
            }
            for site in order_selectors.amc_site_choices(order=order)
        ]
        return Response(SiteChoiceSerializer(sites, many=True).data)


class _AccountsBankAccountView(AccountsBaseView):
    """Bank Accounts: each territory's own (R4, the owner 2026-12-19), as DMS's."""

    def out(self, banks, *, many: bool = False):
        rows = list(banks) if many else [banks]
        data = BankAccountReadSerializer(rows, many=True, context=self.territory_context(rows)).data
        return data if many else data[0]


class AccountsBankAccountListView(_AccountsBankAccountView):
    """
    GET: the accounts of the territory the person works at (the owner: every
    one). `?territory=<id>`: those of the territory a record is filed at, for
    the invoice, payment and sales order forms. `?paying=<id>`: what a payment
    to a vendor or a refund may go out of. POST: a new one; `territory` is the
    owner's to choose.
    """

    required_permissions: ClassVar[list[str]] = []
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": []}

    def get(self, request: Request, org_slug: str) -> Response:
        asked = request.query_params.get("territory")
        paying = request.query_params.get("paying")
        if paying is not None:
            # Money going OUT (Record Payment, Record Refund): `?paying=<id>`, the
            # bill's or credit note's territory, or empty when none is known yet.
            places = [record_territory(self.organization, paying)] if paying else []
            banks = accounts_selectors.list_paying_banks(*places)
        elif asked:
            banks = bank_selectors.list_banks_at(
                territory_id=record_territory(self.organization, asked), root_id=item_root()
            )
        else:
            banks = bank_selectors.list_banks()
        return Response(self.out(banks, many=True))

    def post(self, request: Request, org_slug: str) -> Response:
        payload = BankAccountWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        bank = bank_services.create_bank_account(
            territory_id=filing_place(
                self, request, data.pop("territory", None), what="a bank account"
            ),
            actor_user_id=request.user.id,
            **data,
        )
        return Response(self.out(bank), status=status.HTTP_201_CREATED)


class AccountsBankAccountDetailView(_AccountsBankAccountView):
    required_permissions: ClassVar[list[str]] = []
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "PATCH": [],
        "DELETE": [],
    }

    def patch(self, request: Request, org_slug: str, pk: str) -> Response:
        payload = BankAccountWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("territory", None)  # fixed once made
        bank = bank_services.update_bank_account(bank_id=pk, actor_user_id=request.user.id, **data)
        return Response(self.out(bank))

    def delete(self, request: Request, org_slug: str, pk: str) -> Response:
        bank_services.delete_bank_account(bank_id=pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AccountsAmcTypeChoicesView(AccountsBaseView):
    """
    The AMC types an AMC sales order may name (Q123, the owner 2026-12-19):
    `?territory=<id>`, the territory the order is filed at -- its own active
    types and the organisation's shared ones. No territory: none.
    """

    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        asked = request.query_params.get("territory")
        if not asked:
            return Response([])
        types = offered_amc_types(record_territory(self.organization, asked))
        return Response([{"id": str(t.id), "name": t.name} for t in types])


class AccountsAgentCommissionListView(AccountsBaseView):
    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        is_org_admin = bool(self.is_org_admin)
        commissions = receivable_selectors.list_agent_commissions(
            territory_id=request.territory_id,
            is_org_admin=is_org_admin,
        )
        return Response(commissions)


class AccountsRecordCommissionPaymentView(AccountsBaseView):
    # Write-only: the page's view beside the action (C81).
    required_permissions: ClassVar[list[str]] = []
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    def post(self, request: Request, org_slug: str) -> Response:
        comm_type = request.data.get("type", "COMMISSION")
        reference_id = request.data.get("reference_id")
        payment_ref = request.data.get("payment_ref", "").strip()
        amount_raw = request.data.get("amount")
        amount = (
            float(amount_raw) if amount_raw is not None and str(amount_raw).strip() != "" else None
        )
        paid_at = request.data.get("paid_at") or None
        notes = request.data.get("notes", "").strip()
        proof_files = request.FILES.getlist("proofs") or request.FILES.getlist("proof_files") or []

        if not reference_id:
            return Response(
                {"error": "reference_id is required"}, status=status.HTTP_400_BAD_REQUEST
            )
        if not payment_ref:
            return Response(
                {"error": "Payment reference / UTR is required"}, status=status.HTTP_400_BAD_REQUEST
            )

        if comm_type == "LEAD_FEE":
            enquiry = receivable_services.record_lead_fee_payment(
                enquiry_id=reference_id,
                payment_ref=payment_ref,
                actor_user_id=request.user.id,
                territory_id=request.territory_id,
                amount=amount,
                paid_at=paid_at,
                notes=notes,
                proof_files=proof_files,
            )
            return Response(
                {
                    "status": enquiry.lead_fee_status,
                    "payment_ref": payment_ref,
                    "paid_amount": enquiry.total_lead_fee_paid,
                    "balance_amount": enquiry.lead_fee_balance,
                }
            )
        else:
            quote = receivable_services.record_commission_payment(
                quote_id=reference_id,
                payment_ref=payment_ref,
                actor_user_id=request.user.id,
                territory_id=request.territory_id,
                amount=amount,
                paid_at=paid_at,
                notes=notes,
                proof_files=proof_files,
            )
            return Response(
                {
                    "status": quote.commission_status,
                    "payment_ref": payment_ref,
                    "paid_amount": quote.total_commission_paid,
                    "balance_amount": quote.commission_balance,
                }
            )


def _get_payment_or_404(payment_id: str) -> PaymentReceived:
    payment = receivable_selectors.get_payment(payment_id=payment_id)
    if not payment:
        raise NotFound("Payment not found.")
    return payment


class AccountsOpenInvoicesView(AccountsBaseView):
    """Unpaid / partially paid invoices for a customer (Record Payment grid)."""

    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        invoices = receivable_selectors.list_open_invoices(
            company_id=request.query_params.get("company_id") or None,
            contact_id=request.query_params.get("contact_id") or None,
            invoice_id=request.query_params.get("invoice_id") or None,
        )
        return Response(InvoiceReadSerializer(invoices, many=True).data)


class AccountsPaymentListView(AccountsBaseView):
    """Sales -> Payments Received; POST records a new customer payment."""

    required_permissions: ClassVar[list[str]] = []
    method_permissions: ClassVar[dict[str, list[str]]] = {"POST": []}
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser, JSONParser]

    def get(self, request: Request, org_slug: str) -> Response:
        return Response(
            PaymentReceivedReadSerializer(receivable_selectors.list_payments(), many=True).data
        )

    def post(self, request: Request, org_slug: str) -> Response:
        # A form (proof files attached) is a QueryDict: read it into a plain
        # dict FIRST. Setting a list on the QueryDict stores it as the key's
        # several values, and the serializer then found no `allocations` at
        # all -- "Allocations: This field is required" whenever a proof was
        # attached (found 2026-12-16).
        data = request.data
        if hasattr(data, "getlist"):
            files = ("attachments", "proofs")
            raw = {key: data.get(key) for key in data.keys() if key not in files}
        else:
            raw = dict(data)
        if isinstance(raw.get("allocations"), str):
            try:
                raw["allocations"] = json.loads(raw["allocations"])
            except ValueError:
                raw["allocations"] = []
        payload = RecordPaymentSerializer(data=raw)
        payload.is_valid(raise_exception=True)
        proof_files = request.FILES.getlist("proofs") or request.FILES.getlist("attachments") or []
        payment = receivable_services.record_payment(
            actor_user_id=request.user.id,
            territory_id=self.home_for(PaymentReceived),
            proof_files=proof_files,
            **payload.validated_data,
        )
        fresh = receivable_selectors.get_payment(payment_id=payment.id) or payment
        return Response(PaymentReceivedReadSerializer(fresh).data, status=status.HTTP_201_CREATED)


class AccountsPaymentDetailView(AccountsBaseView):
    """One recorded/voided payment."""

    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str, payment_id: str) -> Response:
        payment = _get_payment_or_404(payment_id)
        return Response(PaymentReceivedReadSerializer(payment).data)


class AccountsPaymentVoidView(AccountsBaseView):
    required_permissions: ClassVar[list[str]] = []

    def post(self, request: Request, org_slug: str, payment_id: str) -> Response:
        _get_payment_or_404(payment_id)
        payload = ReasonSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        receivable_services.void_payment(
            payment_id=payment_id,
            actor_user_id=request.user.id,
            reason=payload.validated_data["reason"],
        )
        fresh = _get_payment_or_404(payment_id)
        return Response(PaymentReceivedReadSerializer(fresh).data)


class AccountsPaymentAttachmentCreateView(AccountsBaseView):
    required_permissions: ClassVar[list[str]] = []
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser]

    def post(self, request: Request, org_slug: str, payment_id: str) -> Response:
        _get_payment_or_404(payment_id)
        file_obj = request.FILES.get("file")
        if not file_obj:
            return Response({"detail": "file is required."}, status=status.HTTP_400_BAD_REQUEST)
        attachment = receivable_services.add_payment_attachment(
            payment_id=payment_id,
            actor_user_id=request.user.id,
            file=file_obj,
        )
        return Response(
            PaymentAttachmentReadSerializer(attachment).data, status=status.HTTP_201_CREATED
        )


class AccountsContactPickerView(AccountsBaseView):
    """
    The customer picker's contact persons (each with its customer), this app's
    own (2026-12-17) -- the people of every customer the person may see.
    """

    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        search = request.query_params.get("search", "").strip()
        contacts = customer_selectors.list_contacts(search=search)
        return Response(ContactPickerSerializer(contacts, many=True).data)
