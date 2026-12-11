from __future__ import annotations

from django.urls import path

from .views import MyOrdersView, StoreCatalogView, StoreCheckoutView

urlpatterns = [
    path("catalog/", StoreCatalogView.as_view(), name="ecommerce-catalog"),
    path("checkout/", StoreCheckoutView.as_view(), name="ecommerce-checkout"),
    path("my-orders/", MyOrdersView.as_view(), name="ecommerce-my-orders"),
]
