"""Research & Development's own endpoints, at `/api/v1/orgs/<org>/rnd/` (2026-12-21)."""

from __future__ import annotations

from django.urls import path

from .manage import dashboard

urlpatterns = [
    path(
        "dashboard/",
        dashboard.RndDashboardView.as_view(),
        name="rnd-dashboard",
    ),
]
