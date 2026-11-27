"""
URLs for Sales.

Mounted by the DMS product router under the org-scoped prefix, so the full
path is /api/v1/orgs/<org_slug>/dms/sales/... --- the org slug travels in the
path, not in the token (C2).
"""

from django.urls import path

from .views import (
    AgentCommissionListView,
    BankAccountDetailView,
    BankAccountListView,
    CurrentDealerProfileView,
    CustomerDetailView,
    CustomerDirectoryView,
    CustomerListView,
    EnquiryConfirmAmcView,
    EnquiryConfirmView,
    EnquiryDetailView,
    EnquiryFollowupCreateView,
    EnquiryFollowupDetailView,
    EnquiryListCreateView,
    EnquiryQuotationDependenciesView,
    EnquiryQuotationDetailView,
    EnquiryQuotationListCreateView,
    EnquiryUnconfirmAmcView,
    EnquiryUnconfirmView,
    ItemDetailView,
    ItemListCreateView,
    ItemStatusView,
    ProductPresetListView,
    RecordCommissionPaymentView,
    TechnoCommercialDocumentDetailView,
    TechnoCommercialDocumentListCreateView,
)

app_name = "dms_sales"

urlpatterns = [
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
    path("enquiries/<uuid:pk>/confirm/", EnquiryConfirmView.as_view(), name="enquiry-confirm"),
    path(
        "enquiries/<uuid:pk>/quotations/<uuid:quote_id>/confirm-amc/",
        EnquiryConfirmAmcView.as_view(),
        name="enquiry-confirm-amc",
    ),
    path(
        "enquiries/<uuid:pk>/quotations/<uuid:quote_id>/unconfirm-amc/",
        EnquiryUnconfirmAmcView.as_view(),
        name="enquiry-unconfirm-amc",
    ),
    path(
        "enquiries/<uuid:pk>/unconfirm/",
        EnquiryUnconfirmView.as_view(),
        name="enquiry-unconfirm",
    ),
    # Static lookups for quotes and master data
    path("dealer-profile/", CurrentDealerProfileView.as_view(), name="dealer-profile"),
    path("customers/", CustomerListView.as_view(), name="customer-list"),
    # Sales -> Customers (the picker above stays the enquiry form's).
    path("customers/directory/", CustomerDirectoryView.as_view(), name="customer-directory"),
    path("customers/<uuid:pk>/", CustomerDetailView.as_view(), name="customer-detail"),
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
