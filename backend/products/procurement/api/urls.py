"""Procurement's own endpoints, at `/api/v1/orgs/<org>/procurement/` (2026-12-17)."""

from __future__ import annotations

from django.urls import path

from .manage import dashboard, forms, items, orders, ratings, vendors

urlpatterns = [
    path(
        "dashboard/",
        dashboard.ProcurementDashboardView.as_view(),
        name="procurement-dashboard",
    ),
    # Vendor ratings (2026-12-19).
    path(
        "vendors/<uuid:vendor_id>/ratings/",
        ratings.ProcurementVendorRatingsView.as_view(),
        name="procurement-vendor-ratings",
    ),
    path(
        "ratings/<uuid:rating_id>/",
        ratings.ProcurementRatingDetailView.as_view(),
        name="procurement-rating",
    ),
    # Suppliers -> Vendors.
    path("vendors/", vendors.ProcurementVendorListView.as_view(), name="procurement-vendors"),
    path(
        "vendors/<uuid:vendor_id>/",
        vendors.ProcurementVendorDetailView.as_view(),
        name="procurement-vendor",
    ),
    path(
        "vendors/<uuid:vendor_id>/status/",
        vendors.ProcurementVendorStatusView.as_view(),
        name="procurement-vendor-status",
    ),
    # Buying -> Purchase Orders.
    path(
        "purchase-orders/",
        orders.ProcurementPurchaseOrderListView.as_view(),
        name="procurement-purchase-orders",
    ),
    path(
        "purchase-orders/<uuid:po_id>/",
        orders.ProcurementPurchaseOrderDetailView.as_view(),
        name="procurement-purchase-order",
    ),
    path(
        "purchase-orders/<uuid:po_id>/send/",
        orders.ProcurementPurchaseOrderSendView.as_view(),
        name="procurement-purchase-order-send",
    ),
    path(
        "purchase-orders/<uuid:po_id>/attachments/",
        orders.ProcurementPurchaseOrderAttachmentView.as_view(),
        name="procurement-purchase-order-attachments",
    ),
    path(
        "purchase-orders/<uuid:po_id>/cancel/",
        orders.ProcurementPurchaseOrderCancelView.as_view(),
        name="procurement-purchase-order-cancel",
    ),
    # Buying -> Items to Reorder.
    path(
        "reorder-items/",
        items.ProcurementReorderItemListView.as_view(),
        name="procurement-reorder-items",
    ),
    # The purchase-order form's helpers: a new item, Owner, item presets, your company.
    path("items/", items.ProcurementItemCreateView.as_view(), name="procurement-items"),
    path(
        "owner-choices/",
        forms.ProcurementOwnerChoicesView.as_view(),
        name="procurement-owner-choices",
    ),
    path("products/", forms.ProcurementProductPresetListView.as_view(), name="procurement-presets"),
    path(
        "dealer-profile/",
        forms.ProcurementCurrentDealerProfileView.as_view(),
        name="procurement-dealer-profile",
    ),
]
