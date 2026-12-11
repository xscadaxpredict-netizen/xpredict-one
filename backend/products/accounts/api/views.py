from __future__ import annotations

from typing import ClassVar

from rest_framework.request import Request
from rest_framework.response import Response

from core.api import TenantAPIView

from .. import selectors
from .serializers import (
    BankAccountReadSerializer,
    InvoiceReadSerializer,
    PaymentReceivedReadSerializer,
    SalesOrderReadSerializer,
)


class AccountsSalesOrderListView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        orders = selectors.list_sales_orders()
        return Response(SalesOrderReadSerializer(orders, many=True).data)


class AccountsInvoiceListView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        invoices = selectors.list_invoices()
        return Response(InvoiceReadSerializer(invoices, many=True).data)


class AccountsPaymentListView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        payments = selectors.list_payments()
        return Response(PaymentReceivedReadSerializer(payments, many=True).data)


class AccountsCommissionListView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        commissions = selectors.list_commissions()
        return Response(list(commissions))


class AccountsBankAccountListView(TenantAPIView):
    required_permissions: ClassVar[list[str]] = []

    def get(self, request: Request, org_slug: str) -> Response:
        banks = selectors.list_bank_accounts()
        return Response(BankAccountReadSerializer(banks, many=True).data)
