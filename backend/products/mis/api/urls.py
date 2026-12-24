"""MIS's own endpoints, at `/api/v1/orgs/<org>/mis/` (2026-12-21)."""

from __future__ import annotations

from django.urls import path

from .manage import dashboard

urlpatterns = [
    path(
        "dashboard/",
        dashboard.MisDashboardView.as_view(),
        name="mis-dashboard",
    ),
]
