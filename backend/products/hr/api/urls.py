"""HR's own endpoints, at `/api/v1/orgs/<org>/hr/` (2026-12-21)."""

from __future__ import annotations

from django.urls import path

from .manage import dashboard

urlpatterns = [
    path(
        "dashboard/",
        dashboard.HrDashboardView.as_view(),
        name="hr-dashboard",
    ),
]
