from __future__ import annotations

from django.urls import path

from .views import InventoryItemListView, InventoryPackageListView

urlpatterns = [
    path("items/", InventoryItemListView.as_view(), name="inventory-items"),
    path("packages/", InventoryPackageListView.as_view(), name="inventory-packages"),
]
