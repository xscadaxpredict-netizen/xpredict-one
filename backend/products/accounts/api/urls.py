from __future__ import annotations

from django.urls import path

from .views import (
    AccountsBankAccountListView,
    AccountsCommissionListView,
    AccountsInvoiceListView,
    AccountsPaymentListView,
    AccountsSalesOrderListView,
)

urlpatterns = [
    path("sales-orders/", AccountsSalesOrderListView.as_view(), name="accounts-sales-orders"),
    path("invoices/", AccountsInvoiceListView.as_view(), name="accounts-invoices"),
    path("payments/", AccountsPaymentListView.as_view(), name="accounts-payments"),
    path("commissions/", AccountsCommissionListView.as_view(), name="accounts-commissions"),
    path("bank-accounts/", AccountsBankAccountListView.as_view(), name="accounts-bank-accounts"),
]
