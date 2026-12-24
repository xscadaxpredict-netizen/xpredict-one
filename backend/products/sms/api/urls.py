from __future__ import annotations

from django.urls import path

from .views import (
    SmsAmcPlanChoicesView,
    SmsAmcPlanDetailView,
    SmsAmcPlanListView,
    SmsAmcPlanStatusView,
    SmsAmcTypeDetailView,
    SmsAmcTypeDocumentDetailView,
    SmsAmcTypeDocumentListView,
    SmsAmcTypeListView,
    SmsAmcTypeTerritoryChoicesView,
    SmsAppointmentChoicesView,
    SmsAppointmentDetailView,
    SmsAppointmentListView,
    SmsAppointmentReportDetailView,
    SmsAppointmentReportFileView,
    SmsAppointmentReportItemChoicesView,
    SmsAppointmentReportListView,
    SmsAppointmentReportPdfView,
    SmsAppointmentReportPhotoDetailView,
    SmsAppointmentReportPhotoListView,
    SmsAppointmentReportReopenView,
    SmsAppointmentReportSignLinkView,
    SmsAppointmentReportSignView,
    SmsAppointmentStatusView,
    SmsAssetChoicesView,
    SmsAssetDetailView,
    SmsAssetListView,
    SmsContactPickerView,
    SmsCustomerDetailView,
    SmsCustomerDirectoryView,
    SmsCustomerListView,
    SmsDashboardView,
    SmsItemDetailView,
    SmsItemListCreateView,
    SmsItemStatusView,
    SmsMaintenanceScheduleChoicesView,
    SmsMaintenanceScheduleDetailView,
    SmsMaintenanceScheduleListView,
    SmsMaintenanceScheduleStatusView,
    SmsMaintenanceVisitActionView,
    SmsOwnerChoicesView,
    SmsPublicAppointmentReportFileView,
    SmsPublicAppointmentReportSignView,
    SmsPublicAppointmentReportView,
    SmsRequestChoicesView,
    SmsRequestConvertView,
    SmsRequestDetailView,
    SmsRequestListView,
    SmsRequestStatusView,
    SmsWorkOrderChoicesView,
    SmsWorkOrderDetailView,
    SmsWorkOrderListView,
    SmsWorkOrderStatusView,
)

urlpatterns = [
    path("dashboard/", SmsDashboardView.as_view(), name="sms-dashboard"),
    path("owner-choices/", SmsOwnerChoicesView.as_view(), name="sms-owner-choices"),
    # Assets
    path("assets/", SmsAssetListView.as_view(), name="sms-asset-list"),
    path("assets/choices/<str:kind>/", SmsAssetChoicesView.as_view(), name="sms-asset-choices"),
    path("assets/<uuid:pk>/", SmsAssetDetailView.as_view(), name="sms-asset-detail"),
    # Requests
    path("requests/", SmsRequestListView.as_view(), name="sms-request-list"),
    path(
        "requests/choices/<str:kind>/",
        SmsRequestChoicesView.as_view(),
        name="sms-request-choices",
    ),
    path("requests/<uuid:pk>/", SmsRequestDetailView.as_view(), name="sms-request-detail"),
    path("requests/<uuid:pk>/status/", SmsRequestStatusView.as_view(), name="sms-request-status"),
    path(
        "requests/<uuid:pk>/convert/",
        SmsRequestConvertView.as_view(),
        name="sms-request-convert",
    ),
    # Work orders
    path("work-orders/", SmsWorkOrderListView.as_view(), name="sms-work-order-list"),
    path(
        "work-orders/choices/<str:kind>/",
        SmsWorkOrderChoicesView.as_view(),
        name="sms-work-order-choices",
    ),
    path(
        "work-orders/<uuid:pk>/",
        SmsWorkOrderDetailView.as_view(),
        name="sms-work-order-detail",
    ),
    path(
        "work-orders/<uuid:pk>/status/",
        SmsWorkOrderStatusView.as_view(),
        name="sms-work-order-status",
    ),
    # Service Appointments
    path("appointments/", SmsAppointmentListView.as_view(), name="sms-appointment-list"),
    path(
        "appointments/choices/<str:kind>/",
        SmsAppointmentChoicesView.as_view(),
        name="sms-appointment-choices",
    ),
    path(
        "appointments/<uuid:pk>/",
        SmsAppointmentDetailView.as_view(),
        name="sms-appointment-detail",
    ),
    path(
        "appointments/<uuid:pk>/status/",
        SmsAppointmentStatusView.as_view(),
        name="sms-appointment-status",
    ),
    # Service Reports
    path(
        "appointment-reports/",
        SmsAppointmentReportListView.as_view(),
        name="sms-appointment-report-list",
    ),
    path(
        "appointment-reports/choices/item/",
        SmsAppointmentReportItemChoicesView.as_view(),
        name="sms-appointment-report-item-choices",
    ),
    path(
        "appointment-reports/<uuid:pk>/",
        SmsAppointmentReportDetailView.as_view(),
        name="sms-appointment-report-detail",
    ),
    path(
        "appointment-reports/<uuid:pk>/photos/",
        SmsAppointmentReportPhotoListView.as_view(),
        name="sms-appointment-report-photos",
    ),
    path(
        "appointment-reports/<uuid:pk>/photos/<uuid:photo_id>/",
        SmsAppointmentReportPhotoDetailView.as_view(),
        name="sms-appointment-report-photo",
    ),
    path(
        "appointment-reports/<uuid:pk>/sign/",
        SmsAppointmentReportSignView.as_view(),
        name="sms-appointment-report-sign",
    ),
    path(
        "appointment-reports/<uuid:pk>/sign-link/",
        SmsAppointmentReportSignLinkView.as_view(),
        name="sms-appointment-report-sign-link",
    ),
    path(
        "appointment-reports/<uuid:pk>/reopen/",
        SmsAppointmentReportReopenView.as_view(),
        name="sms-appointment-report-reopen",
    ),
    path(
        "appointment-reports/<uuid:pk>/pdf/",
        SmsAppointmentReportPdfView.as_view(),
        name="sms-appointment-report-pdf",
    ),
    path(
        "appointment-reports/<uuid:pk>/files/photo/<uuid:photo_id>/",
        SmsAppointmentReportFileView.as_view(),
        name="sms-appointment-report-photo-file",
    ),
    path(
        "appointment-reports/<uuid:pk>/files/<str:kind>/",
        SmsAppointmentReportFileView.as_view(),
        name="sms-appointment-report-file",
    ),
    # AMC Plans & Types
    # A customer signs a service report by link: no sign-in (the token is the credential).
    path(
        "public/appointment-report/<uuid:token>/",
        SmsPublicAppointmentReportView.as_view(),
        name="sms-public-appointment-report",
    ),
    path(
        "public/appointment-report/<uuid:token>/sign/",
        SmsPublicAppointmentReportSignView.as_view(),
        name="sms-public-appointment-report-sign",
    ),
    path(
        "public/appointment-report/<uuid:token>/files/technician-signature/",
        SmsPublicAppointmentReportFileView.as_view(),
        name="sms-public-appointment-report-signature",
    ),
    path(
        "public/appointment-report/<uuid:token>/files/photo/<uuid:photo_id>/",
        SmsPublicAppointmentReportFileView.as_view(),
        name="sms-public-appointment-report-photo",
    ),
    path("amc-plans/", SmsAmcPlanListView.as_view(), name="sms-amc-plan-list"),
    path(
        "amc-plans/choices/<str:kind>/",
        SmsAmcPlanChoicesView.as_view(),
        name="sms-amc-plan-choices",
    ),
    path("amc-plans/<uuid:pk>/", SmsAmcPlanDetailView.as_view(), name="sms-amc-plan-detail"),
    path(
        "amc-plans/<uuid:pk>/status/",
        SmsAmcPlanStatusView.as_view(),
        name="sms-amc-plan-status",
    ),
    path("amc-types/", SmsAmcTypeListView.as_view(), name="sms-amc-type-list"),
    # AMC Types are SMS settings since 2026-12-16 (they were DMS settings).
    path(
        "amc-types/choices/territory/",
        SmsAmcTypeTerritoryChoicesView.as_view(),
        name="sms-amc-type-territory-choices",
    ),
    path("amc-types/<uuid:pk>/", SmsAmcTypeDetailView.as_view(), name="sms-amc-type-detail"),
    path(
        "amc-types/<uuid:pk>/documents/",
        SmsAmcTypeDocumentListView.as_view(),
        name="sms-amc-type-documents",
    ),
    path(
        "amc-types/<uuid:pk>/documents/<uuid:document_id>/",
        SmsAmcTypeDocumentDetailView.as_view(),
        name="sms-amc-type-document-detail",
    ),
    # Scheduled Maintenance
    path(
        "maintenance-schedules/",
        SmsMaintenanceScheduleListView.as_view(),
        name="sms-maintenance-schedule-list",
    ),
    path(
        "maintenance-schedules/choices/<str:kind>/",
        SmsMaintenanceScheduleChoicesView.as_view(),
        name="sms-maintenance-schedule-choices",
    ),
    path(
        "maintenance-schedules/<uuid:pk>/",
        SmsMaintenanceScheduleDetailView.as_view(),
        name="sms-maintenance-schedule-detail",
    ),
    path(
        "maintenance-schedules/<uuid:pk>/status/",
        SmsMaintenanceScheduleStatusView.as_view(),
        name="sms-maintenance-schedule-status",
    ),
    path(
        "maintenance-schedules/<uuid:pk>/visits/",
        SmsMaintenanceVisitActionView.as_view(),
        name="sms-maintenance-schedule-visits",
    ),
    # Items
    path("items/", SmsItemListCreateView.as_view(), name="sms-item-list-create"),
    path("items/<uuid:pk>/", SmsItemDetailView.as_view(), name="sms-item-detail"),
    path("items/<uuid:pk>/status/", SmsItemStatusView.as_view(), name="sms-item-status"),
    # Customers
    path("customers/", SmsCustomerListView.as_view(), name="sms-customer-list"),
    path("contacts/picker/", SmsContactPickerView.as_view(), name="sms-contact-picker"),
    path(
        "customers/directory/",
        SmsCustomerDirectoryView.as_view(),
        name="sms-customer-directory",
    ),
    path("customers/<uuid:pk>/", SmsCustomerDetailView.as_view(), name="sms-customer-detail"),
]
