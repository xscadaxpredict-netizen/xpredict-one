"""
URLs for Sales.

Mounted by the DMS product router under the org-scoped prefix, so the full
path is /api/v1/orgs/<org_slug>/dms/sales/... --- the org slug travels in the
path, not in the token (C2).
"""

from django.urls import path

from .views import (
    AgentCommissionListView,
    AmcTypeChoicesView,
    BankAccountDetailView,
    BankAccountListView,
    ContactPickerView,
    CurrentDealerProfileView,
    CustomerDetailView,
    CustomerDirectoryView,
    CustomerListView,
    EnquiryDetailView,
    EnquiryFollowupCreateView,
    EnquiryFollowupDetailView,
    EnquiryListCreateView,
    EnquiryQuotationDependenciesView,
    EnquiryQuotationDetailView,
    EnquiryQuotationListCreateView,
    InvoiceDetailView,
    InvoiceListView,
    InvoicePreviewView,
    InvoiceVoidView,
    ItemDetailView,
    ItemListCreateView,
    ItemStatusView,
    OpenInvoicesView,
    PackableOrdersView,
    PackageDetailView,
    PackageListView,
    PackageVoidView,
    PaymentAttachmentCreateView,
    PaymentDetailView,
    PaymentListView,
    PaymentVoidView,
    ProductPresetListView,
    QuotationConvertView,
    QuotationListCreateView,
    QuotationRejectView,
    QuotationReopenView,
    QuotationReviseView,
    RecordCommissionPaymentView,
    SalesOrderConfirmView,
    SalesOrderDetailView,
    SalesOrderListView,
    SalesOrderSiteChoicesView,
    SalesOrderVoidView,
    SalesOwnerChoicesView,
    TechnoCommercialDocumentDetailView,
    TechnoCommercialDocumentListCreateView,
)

app_name = "dms_sales"

urlpatterns = [
    path("owner-choices/", SalesOwnerChoicesView.as_view(), name="owner-choices"),
    # Enquiries
    path("enquiries/", EnquiryListCreateView.as_view(), name="enquiry-list-create"),
    path("enquiries/<uuid:pk>/", EnquiryDetailView.as_view(), name="enquiry-detail"),
    path(
        "enquiries/<uuid:pk>/followups/",
        EnquiryFollowupCreateView.as_view(),
        name="enquiry-followup-create",
    ),
    path(
        "enquiries/<uuid:pk>/followups/<uuid:followup_id>/",
        EnquiryFollowupDetailView.as_view(),
        name="enquiry-followup-detail",
    ),
    path(
        "enquiries/<uuid:pk>/quotations/",
        EnquiryQuotationListCreateView.as_view(),
        name="enquiry-quotation-create",
    ),
    path(
        "enquiries/<uuid:pk>/quotations/<uuid:quote_id>/",
        EnquiryQuotationDetailView.as_view(),
        name="enquiry-quotation-detail",
    ),
    path(
        "enquiries/<uuid:pk>/quotations/<uuid:quote_id>/dependencies/",
        EnquiryQuotationDependenciesView.as_view(),
        name="enquiry-quotation-dependencies",
    ),
    # Quote moves and Convert to sales order (2026-11-28).
    path(
        "enquiries/<uuid:pk>/quotations/<uuid:quote_id>/reject/",
        QuotationRejectView.as_view(),
        name="quotation-reject",
    ),
    path(
        "enquiries/<uuid:pk>/quotations/<uuid:quote_id>/revise/",
        QuotationReviseView.as_view(),
        name="quotation-revise",
    ),
    path(
        "enquiries/<uuid:pk>/quotations/<uuid:quote_id>/reopen/",
        QuotationReopenView.as_view(),
        name="quotation-reopen",
    ),
    path(
        "enquiries/<uuid:pk>/quotations/<uuid:quote_id>/convert/",
        QuotationConvertView.as_view(),
        name="quotation-convert",
    ),
    # Invoices (2026-11-30). Every URL ends in a slash (CLAUDE.md).
    path("invoices/", InvoiceListView.as_view(), name="invoice-list"),
    path("invoices/open/", OpenInvoicesView.as_view(), name="invoice-open-list"),
    path("invoices/preview/", InvoicePreviewView.as_view(), name="invoice-preview"),
    path("invoices/<uuid:invoice_id>/", InvoiceDetailView.as_view(), name="invoice-detail"),
    path("invoices/<uuid:invoice_id>/void/", InvoiceVoidView.as_view(), name="invoice-void"),
    # Payments Received
    path("payments/", PaymentListView.as_view(), name="payment-list"),
    path("payments/<uuid:payment_id>/", PaymentDetailView.as_view(), name="payment-detail"),
    path("payments/<uuid:payment_id>/void/", PaymentVoidView.as_view(), name="payment-void"),
    path(
        "payments/<uuid:payment_id>/attachments/",
        PaymentAttachmentCreateView.as_view(),
        name="payment-attachment-create",
    ),
    # QUOTES WITH NO ENQUIRY (the owner, 2026-12-02): the same acts as above,
    # on a quote made on its own for a customer.
    path("quotations/", QuotationListCreateView.as_view(), name="quotation-list-create"),
    path(
        "quotations/<uuid:quote_id>/",
        EnquiryQuotationDetailView.as_view(),
        name="quotation-detail",
    ),
    path(
        "quotations/<uuid:quote_id>/dependencies/",
        EnquiryQuotationDependenciesView.as_view(),
        name="quotation-dependencies",
    ),
    path(
        "quotations/<uuid:quote_id>/reject/",
        QuotationRejectView.as_view(),
        name="standalone-quotation-reject",
    ),
    path(
        "quotations/<uuid:quote_id>/revise/",
        QuotationReviseView.as_view(),
        name="standalone-quotation-revise",
    ),
    path(
        "quotations/<uuid:quote_id>/reopen/",
        QuotationReopenView.as_view(),
        name="standalone-quotation-reopen",
    ),
    path(
        "quotations/<uuid:quote_id>/convert/",
        QuotationConvertView.as_view(),
        name="standalone-quotation-convert",
    ),
    # Sales Orders
    path("sales-orders/", SalesOrderListView.as_view(), name="sales-order-list"),
    path("sales-orders/packable/", PackableOrdersView.as_view(), name="sales-order-packable"),
    # Packaging
    path("packages/", PackageListView.as_view(), name="package-list"),
    path("packages/<uuid:package_id>/", PackageDetailView.as_view(), name="package-detail"),
    path("packages/<uuid:package_id>/void/", PackageVoidView.as_view(), name="package-void"),
    path(
        "sales-orders/<uuid:order_id>/",
        SalesOrderDetailView.as_view(),
        name="sales-order-detail",
    ),
    path(
        "sales-orders/<uuid:order_id>/confirm/",
        SalesOrderConfirmView.as_view(),
        name="sales-order-confirm",
    ),
    path(
        "sales-orders/<uuid:order_id>/void/",
        SalesOrderVoidView.as_view(),
        name="sales-order-void",
    ),
    path(
        "sales-orders/<uuid:order_id>/site-choices/",
        SalesOrderSiteChoicesView.as_view(),
        name="sales-order-site-choices",
    ),
    # Static lookups for quotes and master data
    path("dealer-profile/", CurrentDealerProfileView.as_view(), name="dealer-profile"),
    path("customers/", CustomerListView.as_view(), name="customer-list"),
    # Sales -> Customers (the picker above stays the enquiry form's).
    path("customers/directory/", CustomerDirectoryView.as_view(), name="customer-directory"),
    path("customers/<uuid:pk>/", CustomerDetailView.as_view(), name="customer-detail"),
    # The enquiry form's contact-person picker. No Contacts page (2026-12-01):
    # contact persons are edited on their customer.
    path("contacts/picker/", ContactPickerView.as_view(), name="contact-picker"),
    path("amc-types/", AmcTypeChoicesView.as_view(), name="sales-amc-type-choices"),
    path("banks/", BankAccountListView.as_view(), name="bank-list"),
    path("banks/<uuid:pk>/", BankAccountDetailView.as_view(), name="bank-detail"),
    path("products/", ProductPresetListView.as_view(), name="product-preset-list"),
    # DMS -> Items (2026-11-27): the item list; products/ above is the quote picker.
    path("items/", ItemListCreateView.as_view(), name="item-list-create"),
    path("items/<uuid:pk>/", ItemDetailView.as_view(), name="item-detail"),
    path("items/<uuid:pk>/status/", ItemStatusView.as_view(), name="item-status"),
    # Techno-Commercial Documents
    path(
        "techno-commercial/",
        TechnoCommercialDocumentListCreateView.as_view(),
        name="techno-commercial-list-create",
    ),
    path(
        "techno-commercial/<uuid:pk>/",
        TechnoCommercialDocumentDetailView.as_view(),
        name="techno-commercial-detail",
    ),
    # Agent Commissions & Dues
    path("commissions/", AgentCommissionListView.as_view(), name="agent-commission-list"),
    path(
        "commissions/record-payment/",
        RecordCommissionPaymentView.as_view(),
        name="record-commission-payment",
    ),
]
