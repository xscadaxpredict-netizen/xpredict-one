from __future__ import annotations

from django.urls import path

from .views import ProcurementPurchaseOrderListView, ProcurementVendorListView

urlpatterns = [
    path("orders/", ProcurementPurchaseOrderListView.as_view(), name="procurement-orders"),
    path("vendors/", ProcurementVendorListView.as_view(), name="procurement-vendors"),
]
