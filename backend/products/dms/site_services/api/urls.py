from django.urls import path

from .views import (
    AmcPlanChoicesView,
    AmcPlanDetailView,
    AmcPlanListView,
    AmcPlanStatusView,
    AmcTypeDetailView,
    AmcTypeDocumentDetailView,
    AmcTypeDocumentListView,
    AmcTypeListView,
    AmcTypeTerritoryChoicesView,
    AppointmentChoicesView,
    AppointmentDetailView,
    AppointmentListView,
    AppointmentStatusView,
    AssetChoicesView,
    AssetDetailView,
    AssetListView,
    ComplaintDetailView,
    ComplaintListCreateView,
    ComplaintStatusView,
    MaintenanceScheduleChoicesView,
    MaintenanceScheduleDetailView,
    MaintenanceScheduleListView,
    MaintenanceScheduleStatusView,
    MaintenanceVisitActionView,
    PublicServiceReportSignView,
    PublicServiceReportView,
    RequestChoicesView,
    RequestConvertView,
    RequestDetailView,
    RequestListView,
    RequestStatusView,
    ScheduleDependenciesView,
    ScheduleDetailView,
    ScheduleListCreateView,
    ServiceReportDetailView,
    ServiceReportListCreateView,
    SiteListView,
    SitePeopleView,
    SiteProfileUpdateView,
    VisitCancelView,
    VisitRescheduleView,
    WaterReportDetailView,
    WaterReportListCreateView,
    WorkOrderChoicesView,
    WorkOrderDetailView,
    WorkOrderListView,
    WorkOrderStatusView,
)

app_name = "dms_site_services"

urlpatterns = [
    # Assets (Services -> Assets, 2026-12-01)
    path("assets/", AssetListView.as_view(), name="asset-list"),
    path("assets/choices/<str:kind>/", AssetChoicesView.as_view(), name="asset-choices"),
    path("assets/<uuid:pk>/", AssetDetailView.as_view(), name="asset-detail"),
    # Requests (Services -> Requests, 2026-12-01)
    path("requests/", RequestListView.as_view(), name="request-list"),
    path("requests/choices/<str:kind>/", RequestChoicesView.as_view(), name="request-choices"),
    path("requests/<uuid:pk>/", RequestDetailView.as_view(), name="request-detail"),
    path("requests/<uuid:pk>/status/", RequestStatusView.as_view(), name="request-status"),
    path("requests/<uuid:pk>/convert/", RequestConvertView.as_view(), name="request-convert"),
    # Work orders (Services -> Work Orders, 2026-12-02)
    path("work-orders/", WorkOrderListView.as_view(), name="work-order-list"),
    path(
        "work-orders/choices/<str:kind>/",
        WorkOrderChoicesView.as_view(),
        name="work-order-choices",
    ),
    path("work-orders/<uuid:pk>/", WorkOrderDetailView.as_view(), name="work-order-detail"),
    path(
        "work-orders/<uuid:pk>/status/",
        WorkOrderStatusView.as_view(),
        name="work-order-status",
    ),
    # AMC plans (Services -> AMC Plans, 2026-12-04)
    path("amc-plans/", AmcPlanListView.as_view(), name="amc-plan-list"),
    path(
        "amc-plans/choices/<str:kind>/",
        AmcPlanChoicesView.as_view(),
        name="amc-plan-choices",
    ),
    path("amc-plans/<uuid:pk>/", AmcPlanDetailView.as_view(), name="amc-plan-detail"),
    path(
        "amc-plans/<uuid:pk>/status/",
        AmcPlanStatusView.as_view(),
        name="amc-plan-status",
    ),
    # AMC types (DMS settings -> Masters -> AMC Types, 2026-12-07)
    path("amc-types/", AmcTypeListView.as_view(), name="amc-type-list"),
    path(
        "amc-types/choices/territory/",
        AmcTypeTerritoryChoicesView.as_view(),
        name="amc-type-territory-choices",
    ),
    path("amc-types/<uuid:pk>/", AmcTypeDetailView.as_view(), name="amc-type-detail"),
    path(
        "amc-types/<uuid:pk>/documents/",
        AmcTypeDocumentListView.as_view(),
        name="amc-type-documents",
    ),
    path(
        "amc-types/<uuid:pk>/documents/<uuid:document_id>/",
        AmcTypeDocumentDetailView.as_view(),
        name="amc-type-document-detail",
    ),
    # Scheduled Maintenance (Services -> Scheduled Maintenance, 2026-12-07)
    path(
        "maintenance-schedules/",
        MaintenanceScheduleListView.as_view(),
        name="maintenance-schedule-list",
    ),
    path(
        "maintenance-schedules/choices/<str:kind>/",
        MaintenanceScheduleChoicesView.as_view(),
        name="maintenance-schedule-choices",
    ),
    path(
        "maintenance-schedules/<uuid:pk>/",
        MaintenanceScheduleDetailView.as_view(),
        name="maintenance-schedule-detail",
    ),
    path(
        "maintenance-schedules/<uuid:pk>/status/",
        MaintenanceScheduleStatusView.as_view(),
        name="maintenance-schedule-status",
    ),
    path(
        "maintenance-schedules/<uuid:pk>/visits/",
        MaintenanceVisitActionView.as_view(),
        name="maintenance-schedule-visits",
    ),

    # Service appointments (Services -> Service Appointments, 2026-12-03)
    path("appointments/", AppointmentListView.as_view(), name="appointment-list"),
    path(
        "appointments/choices/<str:kind>/",
        AppointmentChoicesView.as_view(),
        name="appointment-choices",
    ),
    path("appointments/<uuid:pk>/", AppointmentDetailView.as_view(), name="appointment-detail"),
    path(
        "appointments/<uuid:pk>/status/",
        AppointmentStatusView.as_view(),
        name="appointment-status",
    ),

    # Sites
    path("sites/", SiteListView.as_view(), name="site-list"),
    path("sites/<uuid:pk>/profile/", SiteProfileUpdateView.as_view(), name="site-profile-update"),
    path("sites/<uuid:pk>/people/", SitePeopleView.as_view(), name="site-people"),

    # Schedules
    path("schedules/", ScheduleListCreateView.as_view(), name="schedule-list-create"),
    path("schedules/<uuid:pk>/", ScheduleDetailView.as_view(), name="schedule-detail"),
    path("schedules/<uuid:pk>/cancel/", VisitCancelView.as_view(), name="visit-cancel"),
    path("schedules/<uuid:pk>/reschedule/", VisitRescheduleView.as_view(), name="visit-reschedule"),
    path(
        "schedules/<uuid:pk>/dependencies/",
        ScheduleDependenciesView.as_view(),
        name="schedule-dependencies",
    ),

    # Service Reports
    path(
        "service-reports/",
        ServiceReportListCreateView.as_view(),
        name="service-report-list-create",
    ),
    path(
        "service-reports/<uuid:pk>/",
        ServiceReportDetailView.as_view(),
        name="service-report-detail",
    ),
    path(
        "public/report/<uuid:token>/",
        PublicServiceReportView.as_view(),
        name="public-service-report",
    ),
    path(
        "public/report/<uuid:token>/sign/",
        PublicServiceReportSignView.as_view(),
        name="public-service-report-sign",
    ),

    # Water Reports
    path("water-reports/", WaterReportListCreateView.as_view(), name="water-report-list-create"),
    path("water-reports/<uuid:pk>/", WaterReportDetailView.as_view(), name="water-report-detail"),

    # Complaints
    path("complaints/", ComplaintListCreateView.as_view(), name="complaint-list-create"),
    path("complaints/<uuid:pk>/", ComplaintDetailView.as_view(), name="complaint-detail"),
    path("complaints/<uuid:pk>/status/", ComplaintStatusView.as_view(), name="complaint-status"),
]
