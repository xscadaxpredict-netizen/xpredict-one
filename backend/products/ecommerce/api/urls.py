from __future__ import annotations

from django.urls import path

from .manage import views as mv
from .views import MyOrdersView, StoreCatalogView, StoreCheckoutView

urlpatterns = [
    path("dashboard/", mv.EcommerceDashboardView.as_view(), name="ecommerce-dashboard"),
    path("catalog/", StoreCatalogView.as_view(), name="ecommerce-catalog"),
    path("checkout/", StoreCheckoutView.as_view(), name="ecommerce-checkout"),
    path("my-orders/", MyOrdersView.as_view(), name="ecommerce-my-orders"),
    # ---- E-commerce's own views for its Purchase Orders page and the catalog's
    # Add item (2026-12-17) -- `api/manage/views.py`.
    path("items/", mv.EcommerceItemListCreateView.as_view(), name="ecommerce-items"),
    path("items/<uuid:pk>/", mv.EcommerceItemDetailView.as_view(), name="ecommerce-item"),
    path(
        "items/<uuid:pk>/status/",
        mv.EcommerceItemStatusView.as_view(),
        name="ecommerce-item-status",
    ),
    path(
        "purchase-orders/",
        mv.EcommercePurchaseOrderListView.as_view(),
        name="ecommerce-purchase-orders",
    ),
    path(
        "purchase-orders/<uuid:po_id>/",
        mv.EcommercePurchaseOrderDetailView.as_view(),
        name="ecommerce-purchase-order",
    ),
    path(
        "purchase-orders/<uuid:po_id>/send/",
        mv.EcommercePurchaseOrderSendView.as_view(),
        name="ecommerce-purchase-order-send",
    ),
    path(
        "purchase-orders/<uuid:po_id>/attachments/",
        mv.EcommercePurchaseOrderAttachmentView.as_view(),
        name="ecommerce-purchase-order-attachments",
    ),
    path(
        "purchase-orders/<uuid:po_id>/cancel/",
        mv.EcommercePurchaseOrderCancelView.as_view(),
        name="ecommerce-purchase-order-cancel",
    ),
]
