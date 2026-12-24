"""DMS settings -> Masters -> AMC Types, at `/dms/amc-types/` (DMS's own views, 2026-12-17)."""

from __future__ import annotations

from django.urls import path

from .views import (
    DmsAmcTypeDetailView,
    DmsAmcTypeDocumentDetailView,
    DmsAmcTypeDocumentListView,
    DmsAmcTypeListView,
    DmsAmcTypeTerritoryChoicesView,
)

urlpatterns = [
    path("", DmsAmcTypeListView.as_view(), name="dms-amc-type-list"),
    path(
        "choices/territory/",
        DmsAmcTypeTerritoryChoicesView.as_view(),
        name="dms-amc-type-territory-choices",
    ),
    path("<uuid:pk>/", DmsAmcTypeDetailView.as_view(), name="dms-amc-type-detail"),
    path(
        "<uuid:pk>/documents/",
        DmsAmcTypeDocumentListView.as_view(),
        name="dms-amc-type-documents",
    ),
    path(
        "<uuid:pk>/documents/<uuid:document_id>/",
        DmsAmcTypeDocumentDetailView.as_view(),
        name="dms-amc-type-document-detail",
    ),
]
