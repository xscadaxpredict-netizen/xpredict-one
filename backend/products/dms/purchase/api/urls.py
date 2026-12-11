from django.urls import path

from .views import (
    PurchaseOrderCancelView,
    PurchaseOrderDetailView,
    PurchaseOrderHistoryView,
    PurchaseOrderListView,
    PurchaseOrderSendView,
    VendorDetailView,
    VendorListView,
    VendorStatusView,
)

app_name = "dms_purchase"

urlpatterns = [
    path("vendors/", VendorListView.as_view(), name="vendor-list"),
    path("vendors/<uuid:vendor_id>/", VendorDetailView.as_view(), name="vendor-detail"),
    path("vendors/<uuid:vendor_id>/status/", VendorStatusView.as_view(), name="vendor-status"),
    path("purchase-orders/", PurchaseOrderListView.as_view(), name="po-list"),
    path("purchase-orders/<uuid:po_id>/", PurchaseOrderDetailView.as_view(), name="po-detail"),
    path("purchase-orders/<uuid:po_id>/send/", PurchaseOrderSendView.as_view(), name="po-send"),
    path(
        "purchase-orders/<uuid:po_id>/cancel/", PurchaseOrderCancelView.as_view(), name="po-cancel"
    ),
    path(
        "purchase-orders/<uuid:po_id>/history/",
        PurchaseOrderHistoryView.as_view(),
        name="po-history",
    ),
]
