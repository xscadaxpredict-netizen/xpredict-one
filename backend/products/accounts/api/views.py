from __future__ import annotations

import datetime
import json
import uuid
from decimal import Decimal
from typing import ClassVar

from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from core.api import TenantAPIView
from core.organizations.models import Territory
from core.permissions.models import AppCode
from products.dms.item_places import at_the_organisation, filing_place
from products.dms.owners import territory_of, with_checked_owner
from products.dms.purchase.api.uploads import body_and_files
from products.dms.purchase.exceptions import PurchaseOrderNotFoundError, VendorNotFoundError
from products.dms.purchase.models import PurchaseOrder, Vendor
from products.dms.sales.models import Customer
from products.inventory import selectors as inventory_selectors
from products.procurement import selectors as procurement_selectors
from products.procurement import services as procurement_services
from products.procurement.api.manage.ratings import (
    RatingReadSerializer,
    RatingWriteSerializer,
    scores_of,
)
from shared.exceptions import ConflictError, InvalidInputError

from .. import selectors, services
from ..models import Bill, CreditNote, SalesReturn
from .serializers import (
    AccountsPurchaseOrderSerializer,
    ApplyCreditInvoiceSerializer,
    BillReadSerializer,
    BillWriteSerializer,
    CancelPurchaseOrderSerializer,
    CreditNoteReadSerializer,
    CreditNoteWriteSerializer,
    CustomerRecordSerializer,
    CustomerSerializer,
    CustomerWriteSerializer,
    ItemReadSerializer,
    ItemStatusSerializer,
    ItemWriteSerializer,
    PaymentMadeReadSerializer,
    PaymentMadeWriteSerializer,
    PaymentsBatchWriteSerializer,
    PurchaseOrderWriteSerializer,
    RefundCreditNoteSerializer,
    SalesReturnReadSerializer,
    SalesReturnWriteSerializer,
    VendorReadSerializer,
    VendorStatusSerializer,
    VendorWriteSerializer,
    VoidBillSerializer,
    VoidCreditNoteSerializer,
    VoidReasonSerializer,
)


class AccountsBaseView(TenantAPIView):
    """
    Base API view for Accounts endpoints.

    Uses the shared DMS territory tree while keeping permissions/roles separate
    on Accounts views (`required_permissions` / `method_permissions`).
    """

    app_code: str = AppCode.DMS
    required_permissions: ClassVar[list[str]] = []
    required_any_permission: ClassVar[list[str]] = []
    method_permissions: ClassVar[dict[str, list[str]]] = {
        "POST": [],
        "PUT": [],
        "PATCH": [],
        "DELETE": [],
    }

    def home_for(self, model):
        try:
            return super().home_for(model)
        except ConflictError:
            return Territory.objects.root_for(self.organization).id

    def territory_context(self, records) -> dict:
        ids = {r.territory_id for r in records if r and getattr(r, "territory_id", None)}
        names = dict(
            Territory.objects.filter(organization=self.organization, pk__in=ids).values_list(
                "pk", "name"
            )
        )
        return {"territory_names": names, "organisation_name": self.organization.name}


def _query_date(request: Request, name: str):
    """A `YYYY-MM-DD` query value, or None; anything else is a 422."""
    raw = (request.query_params.get(name) or "").strip()
    if not raw:
        return None
    try:
        return datetime.date.fromisoformat(raw)
    except ValueError:
        raise InvalidInputError(f"{name} must be a date (YYYY-MM-DD).") from None


def _plain(value):
    """Money as strings (as every other Accounts read), dates as ISO."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


class AccountsDashboardView(AccountsBaseView):
    """Accounts Home (2026-12-16): totals and company-wise rows for a date range."""

    def get(self, request: Request, org_slug: str) -> Response:
        data = selectors.accounts_dashboard(
            date_from=_query_date(request, "date_from"),
            date_to=_query_date(request, "date_to"),
            customer=request.query_params.get("customer") or None,
            vendor=request.query_params.get("vendor") or None,
        )
        # The inventory asset today, whatever the period picked (2026-12-23).
        data["stock_value"] = inventory_selectors.total_stock_value()
        return Response(_plain(data))


class AccountsCustomerStatementView(AccountsBaseView):
    """A company's passbook: `customer` is its id, or `name:<buyer name>`."""

    def get(self, request: Request, org_slug: str) -> Response:
        customer = (request.query_params.get("customer") or "").strip()
        if not customer:
            raise InvalidInputError("Pick a customer.")
        data = selectors.customer_statement(
            customer=customer,
            date_from=_query_date(request, "date_from"),
            date_to=_query_date(request, "date_to"),
        )
        return Response(_plain(data))


# ---- Items (shared ProductCatalog table) ------------------------------------


class AccountsStockView(AccountsBaseView):
    """
    What a sales order or invoice may still promise (Inventory, 2026-12-23): each tracked
    item's stock. `?order=<id>` leaves that order's own quantities out of what is reserved.
    """

    def get(self, request: Request, org_slug: str) -> Response:
        raw = request.query_params.get("order") or None
        try:
            order_id = uuid.UUID(raw) if raw else None
        except ValueError:
            raise InvalidInputError("That sales order does not exist.") from None
        return Response(inventory_selectors.sellable_stock(except_order_id=order_id))


class _AccountsItemView(AccountsBaseView):
    parser_classes: ClassVar[list] = [MultiPartParser, FormParser, JSONParser]

    def organisation_level(self, request: Request) -> bool:
        return at_the_organisation(request)

    def item_context(self, request: Request, items) -> dict:
        return {
            "request": request,
            "organisation_level": self.organisation_level(request),
            **self.territory_context(items),
        }

    def respond(self, request: Request, item_id, *, status_code=status.HTTP_200_OK) -> Response:
        item = selectors.get_item(item_id=item_id)
        if item is None:
            raise NotFound("Item not found.")
        return Response(
            ItemReadSerializer(item, context=self.item_context(request, [item])).data,
            status=status_code,
        )


class AccountsItemListCreateView(_AccountsItemView):
    def get(self, request: Request, org_slug: str) -> Response:
        items = list(selectors.list_items())
        return Response(
            ItemReadSerializer(items, many=True, context=self.item_context(request, items)).data
        )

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


class AccountsItemDetailView(_AccountsItemView):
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


class AccountsItemStatusView(_AccountsItemView):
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


# ---- Customers (shared Customer table) --------------------------------------


class AccountsCustomerListView(AccountsBaseView):
    def get(self, request: Request, org_slug: str) -> Response:
        search = request.query_params.get("search", "").strip()
        qs = selectors.list_customers(search=search)
        return Response(CustomerSerializer(qs, many=True).data)


class AccountsCustomerDirectoryView(AccountsBaseView):
    def get(self, request: Request, org_slug: str) -> Response:
        customers = list(selectors.list_customer_directory())
        context = self.territory_context(customers)
        return Response(CustomerRecordSerializer(customers, many=True, context=context).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = CustomerWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        home = self.home_for(Customer)
        customer = services.create_customer(
            territory_id=home,
            actor_user_id=request.user.id,
            **with_checked_owner(self.organization, payload.validated_data, territory_id=home),
        )
        record = selectors.get_customer_record(customer_id=customer.id)
        context = self.territory_context([record])
        return Response(
            CustomerRecordSerializer(record, context=context).data,
            status=status.HTTP_201_CREATED,
        )


class AccountsCustomerDetailView(AccountsBaseView):
    def get(self, request: Request, org_slug: str, pk) -> Response:
        record = selectors.get_customer_record(customer_id=pk)
        if not record:
            raise NotFound("Customer not found.")
        context = self.territory_context([record])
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
            ),
        )
        record = selectors.get_customer_record(customer_id=pk)
        context = self.territory_context([record])
        return Response(CustomerRecordSerializer(record, context=context).data)


# ---- Vendors (shared Vendor table) ------------------------------------------


class AccountsVendorListView(AccountsBaseView):
    def get(self, request: Request, org_slug: str) -> Response:
        status_filter = request.query_params.get("status")
        vendors = selectors.list_vendors(status=status_filter)
        # With each vendor's stars (Procurement's ratings, 2026-12-19).
        return Response(
            procurement_selectors.with_ratings(list(VendorReadSerializer(vendors, many=True).data))
        )

    def post(self, request: Request, org_slug: str) -> Response:
        payload = VendorWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        vendor = services.create_vendor(
            territory_id=self.home_for(Vendor),
            actor_user_id=request.user.id,
            data=dict(payload.validated_data),
        )
        return Response(VendorReadSerializer(vendor).data, status=status.HTTP_201_CREATED)


class AccountsVendorDetailView(AccountsBaseView):
    def get(self, request: Request, org_slug: str, vendor_id: str) -> Response:
        vendor = selectors.get_vendor(vendor_id=vendor_id)
        if not vendor:
            raise VendorNotFoundError()
        data = procurement_selectors.with_ratings([dict(VendorReadSerializer(vendor).data)])[0]
        data["purchase_orders"] = selectors.vendor_purchase_orders(vendor_id=vendor.id)
        return Response(data)

    def patch(self, request: Request, org_slug: str, vendor_id: str) -> Response:
        payload = VendorWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        vendor = services.update_vendor(vendor_id=vendor_id, data=dict(payload.validated_data))
        return Response(VendorReadSerializer(vendor).data)


class AccountsVendorStatusView(AccountsBaseView):
    def post(self, request: Request, org_slug: str, vendor_id: str) -> Response:
        payload = VendorStatusSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        vendor = services.set_vendor_status(
            vendor_id=vendor_id,
            status=payload.validated_data["status"],
        )
        return Response(VendorReadSerializer(vendor).data)


# ---- Sales Returns (Accounts models) ----------------------------------------


class AccountsSalesReturnListView(AccountsBaseView):
    def get(self, request: Request, org_slug: str) -> Response:
        returns = selectors.list_sales_returns()
        return Response(SalesReturnReadSerializer(returns, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = SalesReturnWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        sr = services.create_sales_return(
            territory_id=self.home_for(SalesReturn),
            actor_user_id=request.user.id,
            **payload.validated_data,
        )
        return Response(
            SalesReturnReadSerializer(selectors.get_sales_return(sr.id)).data,
            status=status.HTTP_201_CREATED,
        )


class AccountsSalesReturnDetailView(AccountsBaseView):
    def get(self, request: Request, org_slug: str, return_id: uuid.UUID) -> Response:
        return Response(SalesReturnReadSerializer(selectors.get_sales_return(return_id)).data)

    def patch(self, request: Request, org_slug: str, return_id: uuid.UUID) -> Response:
        payload = SalesReturnWriteSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        sr = services.update_sales_return(
            return_id=return_id,
            actor_user_id=request.user.id,
            **payload.validated_data,
        )
        return Response(SalesReturnReadSerializer(selectors.get_sales_return(sr.id)).data)

    def delete(self, request: Request, org_slug: str, return_id: uuid.UUID) -> Response:
        services.delete_sales_return(return_id=return_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AccountsSalesReturnReceiveView(AccountsBaseView):
    def post(self, request: Request, org_slug: str, return_id: uuid.UUID) -> Response:
        sr = services.receive_sales_return(return_id=return_id, actor_user_id=request.user.id)
        return Response(SalesReturnReadSerializer(selectors.get_sales_return(sr.id)).data)


class AccountsSalesReturnCancelView(AccountsBaseView):
    def post(self, request: Request, org_slug: str, return_id: uuid.UUID) -> Response:
        sr = services.cancel_sales_return(return_id=return_id, actor_user_id=request.user.id)
        return Response(SalesReturnReadSerializer(selectors.get_sales_return(sr.id)).data)


# ---- Credit Notes (Accounts models) -----------------------------------------


class AccountsCreditNoteListView(AccountsBaseView):
    def get(self, request: Request, org_slug: str) -> Response:
        notes = selectors.list_credit_notes()
        return Response(CreditNoteReadSerializer(notes, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = CreditNoteWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        cn = services.create_credit_note(
            territory_id=self.home_for(CreditNote),
            actor_user_id=request.user.id,
            **payload.validated_data,
        )
        return Response(
            CreditNoteReadSerializer(selectors.get_credit_note(cn.id)).data,
            status=status.HTTP_201_CREATED,
        )


class AccountsCreditNoteDetailView(AccountsBaseView):
    def get(self, request: Request, org_slug: str, credit_note_id: uuid.UUID) -> Response:
        return Response(CreditNoteReadSerializer(selectors.get_credit_note(credit_note_id)).data)


class AccountsCreditNoteApplyInvoiceView(AccountsBaseView):
    def post(self, request: Request, org_slug: str, credit_note_id: uuid.UUID) -> Response:
        payload = ApplyCreditInvoiceSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.apply_credit_to_invoice(
            credit_note_id=credit_note_id,
            actor_user_id=request.user.id,
            **payload.validated_data,
        )
        return Response(CreditNoteReadSerializer(selectors.get_credit_note(credit_note_id)).data)


class AccountsCreditNoteRefundView(AccountsBaseView):
    def post(self, request: Request, org_slug: str, credit_note_id: uuid.UUID) -> Response:
        payload = RefundCreditNoteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.refund_credit_note(
            credit_note_id=credit_note_id,
            actor_user_id=request.user.id,
            **payload.validated_data,
        )
        return Response(CreditNoteReadSerializer(selectors.get_credit_note(credit_note_id)).data)


class AccountsCreditNoteVoidView(AccountsBaseView):
    def post(self, request: Request, org_slug: str, credit_note_id: uuid.UUID) -> Response:
        payload = VoidCreditNoteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.void_credit_note(
            credit_note_id=credit_note_id,
            actor_user_id=request.user.id,
            **payload.validated_data,
        )
        return Response(CreditNoteReadSerializer(selectors.get_credit_note(credit_note_id)).data)


# ---- Purchase Orders (shared PurchaseOrder table) ---------------------------
#
# Accounts' own copy of DMS -> Purchase's endpoints (the owner, 2026-12-15: a
# Purchase Orders sub-module beside Bills), calling the SAME purchase services.
# Open like the rest of Accounts (the owner, 2026-12-15).


class AccountsPurchaseOrderListView(AccountsBaseView):
    parser_classes: ClassVar[list] = [JSONParser, MultiPartParser, FormParser]

    def get(self, request: Request, org_slug: str) -> Response:
        orders = list(
            selectors.list_purchase_orders(
                status=request.query_params.get("status"),
                vendor_id=request.query_params.get("vendor_id"),
            )
        )
        context = {"live_bills": selectors.live_bills_by_order(po.pk for po in orders)}
        return Response(AccountsPurchaseOrderSerializer(orders, many=True, context=context).data)

    def post(self, request: Request, org_slug: str) -> Response:
        body, files, _ = body_and_files(request)
        payload = PurchaseOrderWriteSerializer(data=body)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        send_now = bool(data.pop("send_now", False))
        territory_id = self.home_for(PurchaseOrder)
        po = services.create_purchase_order(
            territory_id=territory_id,
            actor_user_id=request.user.id,
            data=with_checked_owner(self.organization, data, territory_id=territory_id),
            send_now=send_now,
            files=files,
        )
        return Response(AccountsPurchaseOrderSerializer(po).data, status=status.HTTP_201_CREATED)


class AccountsPurchaseOrderDetailView(AccountsBaseView):
    parser_classes: ClassVar[list] = [JSONParser, MultiPartParser, FormParser]

    def get(self, request: Request, org_slug: str, po_id: str) -> Response:
        po = selectors.get_purchase_order(po_id=po_id)
        if not po:
            raise PurchaseOrderNotFoundError()
        return Response(AccountsPurchaseOrderSerializer(po).data)

    def patch(self, request: Request, org_slug: str, po_id: str) -> Response:
        body, files, remove = body_and_files(request)
        payload = PurchaseOrderWriteSerializer(data=body, partial=True)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data.pop("send_now", None)
        po = services.update_purchase_order(
            po_id=po_id,
            actor_user_id=request.user.id,
            data=with_checked_owner(
                self.organization, data, territory_id=territory_of(PurchaseOrder, po_id)
            ),
            files=files,
            remove_attachment_ids=remove,
        )
        return Response(AccountsPurchaseOrderSerializer(po).data)

    def delete(self, request: Request, org_slug: str, po_id: str) -> Response:
        services.delete_purchase_order(po_id=po_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AccountsPurchaseOrderSendView(AccountsBaseView):
    def post(self, request: Request, org_slug: str, po_id: str) -> Response:
        po = services.send_purchase_order(po_id=po_id, actor_user_id=request.user.id)
        return Response(AccountsPurchaseOrderSerializer(po).data)


class AccountsPurchaseOrderCancelView(AccountsBaseView):
    def post(self, request: Request, org_slug: str, po_id: str) -> Response:
        payload = CancelPurchaseOrderSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        po = services.cancel_purchase_order(
            po_id=po_id,
            actor_user_id=request.user.id,
            reason=payload.validated_data.get("reason", ""),
        )
        return Response(AccountsPurchaseOrderSerializer(po).data)


# ---- Bills (Accounts models) -------------------------------------------------


class AccountsBillListView(AccountsBaseView):
    parser_classes: ClassVar[list] = [JSONParser, MultiPartParser, FormParser]

    def get(self, request: Request, org_slug: str) -> Response:
        bills = selectors.list_bills(
            status=request.query_params.get("status"),
            vendor_id=request.query_params.get("vendor_id"),
        )
        return Response(BillReadSerializer(bills, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        # With the vendor's bill attached it comes as a form whose `payload` is the JSON.
        body, files, _ = body_and_files(request)
        payload = BillWriteSerializer(data=body)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        # From an order the order decides where it is filed (the service);
        # standalone, where this person files records.
        territory_id = None if data.get("purchase_order_id") else self.home_for(Bill)
        bill = services.create_bill(
            territory_id=territory_id, actor_user_id=request.user.id, files=files, **data
        )
        return Response(
            BillReadSerializer(selectors.get_bill(bill.pk)).data, status=status.HTTP_201_CREATED
        )


class AccountsBillChoicesView(AccountsBaseView):
    """GET: what the New Bill form starts from (`?purchase_order=<id>` for an order's)."""

    def get(self, request: Request, org_slug: str) -> Response:
        po_id = request.query_params.get("purchase_order") or None
        if po_id:
            return Response(services.prepare_bill(purchase_order_id=po_id))
        choices = services.prepare_bill(territory_id=self.home_for(Bill))
        vendor_id = request.query_params.get("vendor") or None
        if vendor_id:
            choices.update(services.vendor_details(vendor_id))
        return Response(choices)


class AccountsBillPreviewView(AccountsBaseView):
    """POST: View & Confirm -- the bill as Create would save it; nothing is saved."""

    def post(self, request: Request, org_slug: str) -> Response:
        payload = BillWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        territory_id = None if data.get("purchase_order_id") else self.home_for(Bill)
        return Response(services.preview_bill(territory_id=territory_id, **data))


class AccountsBillDetailView(AccountsBaseView):
    def get(self, request: Request, org_slug: str, bill_id: uuid.UUID) -> Response:
        return Response(BillReadSerializer(selectors.get_bill(bill_id)).data)


class AccountsBillVoidView(AccountsBaseView):
    def post(self, request: Request, org_slug: str, bill_id: uuid.UUID) -> Response:
        payload = VoidBillSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        selectors.get_bill(bill_id)  # out of reach -> 404 before any write
        services.void_bill(
            bill_id=bill_id,
            actor_user_id=request.user.id,
            reason=payload.validated_data.get("reason", ""),
        )
        return Response(BillReadSerializer(selectors.get_bill(bill_id)).data)


# ---- Payments Made -------------------------------------------------------------


def _form_or_json(request: Request, *json_fields: str) -> dict:
    """
    The body as a dict, sent either as JSON or as a form with files (proof of
    payment, 2026-12-15) -- where list fields come as JSON text.
    """
    raw = request.data
    if hasattr(raw, "getlist"):
        data = {key: raw.get(key) for key in raw.keys() if key != "attachments"}
        for name in json_fields:
            if isinstance(data.get(name), str):
                try:
                    data[name] = json.loads(data[name])
                except ValueError:
                    data[name] = []
        return data
    return dict(raw)


def _proofs(request: Request) -> list:
    return request.FILES.getlist("attachments")


class AccountsPaymentMadeListView(AccountsBaseView):
    parser_classes: ClassVar[list] = [JSONParser, MultiPartParser, FormParser]

    def get(self, request: Request, org_slug: str) -> Response:
        payments = selectors.list_payments_made(
            status=request.query_params.get("status"),
            vendor_id=request.query_params.get("vendor_id"),
        )
        return Response(PaymentMadeReadSerializer(payments, many=True).data)

    def post(self, request: Request, org_slug: str) -> Response:
        payload = PaymentMadeWriteSerializer(data=_form_or_json(request, "allocations"))
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data["allocations"] = [dict(a) for a in data["allocations"]]
        # Filed where its first bill is (the service).
        payment = services.record_payment_made(
            actor_user_id=request.user.id, proof_files=_proofs(request), **data
        )
        return Response(
            PaymentMadeReadSerializer(selectors.get_payment_made(payment.pk)).data,
            status=status.HTTP_201_CREATED,
        )


class AccountsPaymentMadeOpenBillsView(AccountsBaseView):
    """GET: the bills a payment can settle -- `?vendor=<id>`, or `?bill=<id>` for that bill's."""

    def get(self, request: Request, org_slug: str) -> Response:
        bills = services.open_bills(
            vendor_id=request.query_params.get("vendor") or None,
            bill_id=request.query_params.get("bill") or None,
        )
        return Response(BillReadSerializer(bills, many=True).data)


class AccountsPaymentMadeDetailView(AccountsBaseView):
    def get(self, request: Request, org_slug: str, payment_id: uuid.UUID) -> Response:
        return Response(PaymentMadeReadSerializer(selectors.get_payment_made(payment_id)).data)


class AccountsPaymentMadeVoidView(AccountsBaseView):
    def post(self, request: Request, org_slug: str, payment_id: uuid.UUID) -> Response:
        payload = VoidReasonSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        selectors.get_payment_made(payment_id)  # out of reach -> 404 before any write
        services.void_payment_made(
            payment_id=payment_id,
            actor_user_id=request.user.id,
            reason=payload.validated_data["reason"],
        )
        return Response(PaymentMadeReadSerializer(selectors.get_payment_made(payment_id)).data)


class AccountsPaymentMadeProofView(AccountsBaseView):
    """POST files (`attachments`): proof added to a recorded payment later."""

    parser_classes: ClassVar[list] = [MultiPartParser, FormParser]

    def post(self, request: Request, org_slug: str, payment_id: uuid.UUID) -> Response:
        selectors.get_payment_made(payment_id)  # in the caller's reach, or 404
        services.add_payment_made_proof(
            payment_id=payment_id, files=_proofs(request), actor_user_id=request.user.id
        )
        return Response(PaymentMadeReadSerializer(selectors.get_payment_made(payment_id)).data)


class AccountsPurchaseOrderAttachmentView(AccountsBaseView):
    """POST files (`attachments`): kept on the order -- the PO hard copy, a signed scan."""

    parser_classes: ClassVar[list] = [MultiPartParser, FormParser]

    def post(self, request: Request, org_slug: str, po_id: str) -> Response:
        if not selectors.get_purchase_order(po_id=po_id):  # in reach, or 404
            raise PurchaseOrderNotFoundError()
        po = services.add_purchase_order_attachments(
            po_id=po_id,
            files=request.FILES.getlist("attachments"),
            actor_user_id=request.user.id,
        )
        return Response(AccountsPurchaseOrderSerializer(po).data)


class AccountsBillAttachmentView(AccountsBaseView):
    """POST files (`attachments`): the vendor's bill, added to a recorded bill later."""

    parser_classes: ClassVar[list] = [MultiPartParser, FormParser]

    def post(self, request: Request, org_slug: str, bill_id: uuid.UUID) -> Response:
        selectors.get_bill(bill_id)  # in the caller's reach, or 404
        services.add_bill_attachments(
            bill_id=bill_id,
            files=request.FILES.getlist("attachments"),
            actor_user_id=request.user.id,
        )
        return Response(BillReadSerializer(selectors.get_bill(bill_id)).data)


# ---- Payment Planner (the owner, 2026-12-19) -----------------------------------


class AccountsPaymentPlannerView(AccountsBaseView):
    """GET: every bill with money owed, soonest due first (`?vendor=<id>` for one vendor's)."""

    def get(self, request: Request, org_slug: str) -> Response:
        rows = selectors.payables_planner(vendor_id=request.query_params.get("vendor") or None)
        # Each vendor's stars (Procurement's ratings), for the planner's sort by rating.
        stars = procurement_selectors.rating_summary(
            {r["vendor_id"] for r in rows if r["vendor_id"]}
        )
        for row in rows:
            got = stars.get(row["vendor_id"] or "", {})
            row["vendor_rating"] = got.get("rating", 0)
            row["vendor_rating_count"] = got.get("rating_count", 0)
        return Response(rows)


class AccountsPaymentsBatchView(AccountsBaseView):
    """POST: record the planner's chosen payments -- one per vendor, one transaction."""

    def post(self, request: Request, org_slug: str) -> Response:
        payload = PaymentsBatchWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        data["allocations"] = [dict(a) for a in data["allocations"]]
        payments = services.record_payments_batch(actor_user_id=request.user.id, **data)
        return Response(
            PaymentMadeReadSerializer(
                [selectors.get_payment_made(p.pk) for p in payments], many=True
            ).data,
            status=status.HTTP_201_CREATED,
        )


# ---- Vendor ratings, seen and given from Accounts (2026-12-19) --------------------
# Procurement owns ratings; these are Accounts' own views calling its services.


class AccountsBillRatingView(AccountsBaseView):
    """GET the rating given from this bill (or null); PUT rates its vendor (again = edit)."""

    def get(self, request: Request, org_slug: str, bill_id: uuid.UUID) -> Response:
        selectors.get_bill(bill_id)  # in reach, or 404
        rating = procurement_selectors.bill_rating(bill_id)
        return Response(RatingReadSerializer(rating).data if rating else None)

    def put(self, request: Request, org_slug: str, bill_id: uuid.UUID) -> Response:
        selectors.get_bill(bill_id)  # in reach, or 404
        payload = RatingWriteSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        rating = procurement_services.rate_vendor(
            actor_user_id=request.user.id,
            bill_id=bill_id,
            scores=scores_of(payload.validated_data),
            comment=payload.validated_data["comment"],
        )
        return Response(RatingReadSerializer(rating).data)


class AccountsVendorRatingsView(AccountsBaseView):
    """GET a vendor's ratings (its Ratings tab in Accounts)."""

    def get(self, request: Request, org_slug: str, vendor_id: uuid.UUID) -> Response:
        if not selectors.get_vendor(vendor_id=vendor_id):
            raise VendorNotFoundError()
        return Response(
            RatingReadSerializer(procurement_selectors.vendor_ratings(vendor_id), many=True).data
        )
