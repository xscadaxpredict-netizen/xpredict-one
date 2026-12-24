from __future__ import annotations

from django.urls import path

from .forms import views as fv
from .sales import views as sv
from .views import (
    AccountsBillAttachmentView,
    AccountsBillChoicesView,
    AccountsBillDetailView,
    AccountsBillListView,
    AccountsBillPreviewView,
    AccountsBillRatingView,
    AccountsBillVoidView,
    AccountsCreditNoteApplyInvoiceView,
    AccountsCreditNoteDetailView,
    AccountsCreditNoteListView,
    AccountsCreditNoteRefundView,
    AccountsCreditNoteVoidView,
    AccountsCustomerDetailView,
    AccountsCustomerDirectoryView,
    AccountsCustomerListView,
    AccountsCustomerStatementView,
    AccountsDashboardView,
    AccountsItemDetailView,
    AccountsItemListCreateView,
    AccountsItemStatusView,
    AccountsPaymentMadeDetailView,
    AccountsPaymentMadeListView,
    AccountsPaymentMadeOpenBillsView,
    AccountsPaymentMadeProofView,
    AccountsPaymentMadeVoidView,
    AccountsPaymentPlannerView,
    AccountsPaymentsBatchView,
    AccountsPurchaseOrderAttachmentView,
    AccountsPurchaseOrderCancelView,
    AccountsPurchaseOrderDetailView,
    AccountsPurchaseOrderListView,
    AccountsPurchaseOrderSendView,
    AccountsSalesReturnCancelView,
    AccountsSalesReturnDetailView,
    AccountsSalesReturnListView,
    AccountsSalesReturnReceiveView,
    AccountsStockView,
    AccountsVendorDetailView,
    AccountsVendorListView,
    AccountsVendorRatingsView,
    AccountsVendorStatusView,
)

urlpatterns = [
    # ---- Accounts' own form helpers (2026-12-17): Owner field, item presets,
    # your company's "from" details -- `api/forms/views.py`.
    path("owner-choices/", fv.AccountsOwnerChoicesView.as_view(), name="accounts-owner-choices"),
    path("products/", fv.AccountsProductPresetListView.as_view(), name="accounts-item-presets"),
    path(
        "dealer-profile/",
        fv.AccountsCurrentDealerProfileView.as_view(),
        name="accounts-dealer-profile",
    ),
    # ---- Accounts' OWN sales pages (2026-12-17): invoices, payments received,
    # sales orders, commissions, bank accounts -- `api/sales/views.py`.
    path("invoices/", sv.AccountsInvoiceListView.as_view(), name="accounts-invoices"),
    path("invoices/open/", sv.AccountsOpenInvoicesView.as_view(), name="accounts-invoices-open"),
    path(
        "invoices/preview/",
        sv.AccountsInvoicePreviewView.as_view(),
        name="accounts-invoice-preview",
    ),
    path(
        "invoices/<uuid:invoice_id>/",
        sv.AccountsInvoiceDetailView.as_view(),
        name="accounts-invoice-detail",
    ),
    path(
        "invoices/<uuid:invoice_id>/void/",
        sv.AccountsInvoiceVoidView.as_view(),
        name="accounts-invoice-void",
    ),
    path("payments/", sv.AccountsPaymentListView.as_view(), name="accounts-payments"),
    path(
        "payments/<uuid:payment_id>/",
        sv.AccountsPaymentDetailView.as_view(),
        name="accounts-payment-detail",
    ),
    path(
        "payments/<uuid:payment_id>/void/",
        sv.AccountsPaymentVoidView.as_view(),
        name="accounts-payment-void",
    ),
    path(
        "payments/<uuid:payment_id>/attachments/",
        sv.AccountsPaymentAttachmentCreateView.as_view(),
        name="accounts-payment-attachments",
    ),
    path("sales-orders/", sv.AccountsSalesOrderListView.as_view(), name="accounts-sales-orders"),
    path(
        "sales-orders/<uuid:order_id>/",
        sv.AccountsSalesOrderDetailView.as_view(),
        name="accounts-sales-order-detail",
    ),
    path(
        "sales-orders/<uuid:order_id>/confirm/",
        sv.AccountsSalesOrderConfirmView.as_view(),
        name="accounts-sales-order-confirm",
    ),
    path(
        "sales-orders/<uuid:order_id>/void/",
        sv.AccountsSalesOrderVoidView.as_view(),
        name="accounts-sales-order-void",
    ),
    path(
        "sales-orders/<uuid:order_id>/site-choices/",
        sv.AccountsSalesOrderSiteChoicesView.as_view(),
        name="accounts-sales-order-site-choices",
    ),
    path(
        "contacts/picker/",
        sv.AccountsContactPickerView.as_view(),
        name="accounts-contact-picker",
    ),
    # The AMC types a sales order may name (Q123).
    path(
        "amc-types/",
        sv.AccountsAmcTypeChoicesView.as_view(),
        name="accounts-amc-type-choices",
    ),
    path("banks/", sv.AccountsBankAccountListView.as_view(), name="accounts-banks"),
    path("banks/<uuid:pk>/", sv.AccountsBankAccountDetailView.as_view(), name="accounts-bank"),
    path("commissions/", sv.AccountsAgentCommissionListView.as_view(), name="accounts-commissions"),
    path(
        "commissions/record-payment/",
        sv.AccountsRecordCommissionPaymentView.as_view(),
        name="accounts-record-commission-payment",
    ),
    path("dashboard/", AccountsDashboardView.as_view(), name="accounts-dashboard"),
    path(
        "customer-statement/",
        AccountsCustomerStatementView.as_view(),
        name="accounts-customer-statement",
    ),
    # Shared Items, Customers, and Vendors (single source of truth)
    path("stock/", AccountsStockView.as_view(), name="accounts-stock"),
    path("items/", AccountsItemListCreateView.as_view(), name="accounts-item-list-create"),
    path("items/<uuid:pk>/", AccountsItemDetailView.as_view(), name="accounts-item-detail"),
    path("items/<uuid:pk>/status/", AccountsItemStatusView.as_view(), name="accounts-item-status"),
    path("customers/", AccountsCustomerListView.as_view(), name="accounts-customer-list"),
    path(
        "customers/directory/",
        AccountsCustomerDirectoryView.as_view(),
        name="accounts-customer-directory",
    ),
    path(
        "customers/<uuid:pk>/",
        AccountsCustomerDetailView.as_view(),
        name="accounts-customer-detail",
    ),
    path("vendors/", AccountsVendorListView.as_view(), name="accounts-vendor-list"),
    path(
        "vendors/<uuid:vendor_id>/",
        AccountsVendorDetailView.as_view(),
        name="accounts-vendor-detail",
    ),
    path(
        "vendors/<uuid:vendor_id>/status/",
        AccountsVendorStatusView.as_view(),
        name="accounts-vendor-status",
    ),
    # Sales Returns
    path("sales-returns/", AccountsSalesReturnListView.as_view(), name="accounts-sales-returns"),
    path(
        "sales-returns/<uuid:return_id>/",
        AccountsSalesReturnDetailView.as_view(),
        name="accounts-sales-return-detail",
    ),
    path(
        "sales-returns/<uuid:return_id>/receive/",
        AccountsSalesReturnReceiveView.as_view(),
        name="accounts-sales-return-receive",
    ),
    path(
        "sales-returns/<uuid:return_id>/cancel/",
        AccountsSalesReturnCancelView.as_view(),
        name="accounts-sales-return-cancel",
    ),
    # Credit Notes
    path("credit-notes/", AccountsCreditNoteListView.as_view(), name="accounts-credit-notes"),
    path(
        "credit-notes/<uuid:credit_note_id>/",
        AccountsCreditNoteDetailView.as_view(),
        name="accounts-credit-note-detail",
    ),
    path(
        "credit-notes/<uuid:credit_note_id>/apply-invoice/",
        AccountsCreditNoteApplyInvoiceView.as_view(),
        name="accounts-credit-note-apply-invoice",
    ),
    path(
        "credit-notes/<uuid:credit_note_id>/refund/",
        AccountsCreditNoteRefundView.as_view(),
        name="accounts-credit-note-refund",
    ),
    path(
        "credit-notes/<uuid:credit_note_id>/void/",
        AccountsCreditNoteVoidView.as_view(),
        name="accounts-credit-note-void",
    ),
    path(
        "purchase-orders/", AccountsPurchaseOrderListView.as_view(), name="accounts-purchase-orders"
    ),
    path(
        "purchase-orders/<uuid:po_id>/",
        AccountsPurchaseOrderDetailView.as_view(),
        name="accounts-purchase-order-detail",
    ),
    path(
        "purchase-orders/<uuid:po_id>/send/",
        AccountsPurchaseOrderSendView.as_view(),
        name="accounts-purchase-order-send",
    ),
    path(
        "purchase-orders/<uuid:po_id>/cancel/",
        AccountsPurchaseOrderCancelView.as_view(),
        name="accounts-purchase-order-cancel",
    ),
    path("bills/", AccountsBillListView.as_view(), name="accounts-bills"),
    path("bills/choices/", AccountsBillChoicesView.as_view(), name="accounts-bill-choices"),
    path("bills/preview/", AccountsBillPreviewView.as_view(), name="accounts-bill-preview"),
    path("bills/<uuid:bill_id>/", AccountsBillDetailView.as_view(), name="accounts-bill-detail"),
    path(
        "bills/<uuid:bill_id>/rating/",
        AccountsBillRatingView.as_view(),
        name="accounts-bill-rating",
    ),
    path(
        "vendors/<uuid:vendor_id>/ratings/",
        AccountsVendorRatingsView.as_view(),
        name="accounts-vendor-ratings",
    ),
    path(
        "bills/<uuid:bill_id>/attachments/",
        AccountsBillAttachmentView.as_view(),
        name="accounts-bill-attachments",
    ),
    path(
        "purchase-orders/<uuid:po_id>/attachments/",
        AccountsPurchaseOrderAttachmentView.as_view(),
        name="accounts-purchase-order-attachments",
    ),
    path("bills/<uuid:bill_id>/void/", AccountsBillVoidView.as_view(), name="accounts-bill-void"),
    path("payments-made/", AccountsPaymentMadeListView.as_view(), name="accounts-payments-made"),
    path(
        "payables/planner/", AccountsPaymentPlannerView.as_view(), name="accounts-payment-planner"
    ),
    path(
        "payments-made/batch/",
        AccountsPaymentsBatchView.as_view(),
        name="accounts-payments-made-batch",
    ),
    path(
        "payments-made/open-bills/",
        AccountsPaymentMadeOpenBillsView.as_view(),
        name="accounts-payments-made-open-bills",
    ),
    path(
        "payments-made/<uuid:payment_id>/",
        AccountsPaymentMadeDetailView.as_view(),
        name="accounts-payment-made-detail",
    ),
    path(
        "payments-made/<uuid:payment_id>/proofs/",
        AccountsPaymentMadeProofView.as_view(),
        name="accounts-payment-made-proofs",
    ),
    path(
        "payments-made/<uuid:payment_id>/void/",
        AccountsPaymentMadeVoidView.as_view(),
        name="accounts-payment-made-void",
    ),
]
