"""Inventory's own endpoints, at `/api/v1/orgs/<org>/inventory/` (2026-12-17)."""

from __future__ import annotations

from django.urls import path

from .manage import customers, items, packaging, receives, reports, shipments, stock

urlpatterns = [
    # The New Package form's customer picker.
    path("customers/", customers.InventoryCustomerListView.as_view(), name="inventory-customers"),
    # Catalog -> Items.
    path("items/", items.InventoryItemListCreateView.as_view(), name="inventory-items"),
    path("items/<uuid:pk>/", items.InventoryItemDetailView.as_view(), name="inventory-item"),
    path(
        "items/<uuid:pk>/status/",
        items.InventoryItemStatusView.as_view(),
        name="inventory-item-status",
    ),
    # Stock (Step 1, 2026-12-22): on hand, an item's Stock tab, the ledger, adjustments.
    path("stock/", stock.StockOnHandView.as_view(), name="inventory-stock"),
    path("stock/movements/", stock.StockMovementsView.as_view(), name="inventory-movements"),
    path("stock/items/<uuid:item_id>/", stock.ItemStockView.as_view(), name="inventory-item-stock"),
    path(
        "stock/items/<uuid:item_id>/ledger/",
        stock.StockLedgerView.as_view(),
        name="inventory-stock-ledger",
    ),
    path(
        "adjustments/",
        stock.AdjustmentListCreateView.as_view(),
        name="inventory-adjustments",
    ),
    path(
        "adjustments/<uuid:adjustment_id>/",
        stock.AdjustmentDetailView.as_view(),
        name="inventory-adjustment",
    ),
    path(
        "adjustments/<uuid:adjustment_id>/post/",
        stock.AdjustmentPostView.as_view(),
        name="inventory-adjustment-post",
    ),
    path(
        "adjustments/<uuid:adjustment_id>/void/",
        stock.AdjustmentVoidView.as_view(),
        name="inventory-adjustment-void",
    ),
    # Settings -> Adjustment reasons.
    path(
        "settings/adjustment-reasons/",
        stock.ReasonListCreateView.as_view(),
        name="inventory-reasons",
    ),
    path(
        "settings/adjustment-reasons/<uuid:reason_id>/",
        stock.ReasonDetailView.as_view(),
        name="inventory-reason",
    ),
    # Home and Reports (Step 4, 2026-12-23).
    path("dashboard/", reports.InventoryDashboardView.as_view(), name="inventory-dashboard"),
    path(
        "reports/stock-summary/",
        reports.StockSummaryView.as_view(),
        name="inventory-stock-summary",
    ),
    # Inbound -> Purchase Receives (Step 2, 2026-12-23).
    path(
        "receivable-orders/",
        receives.ReceivableOrderListView.as_view(),
        name="inventory-receivable-orders",
    ),
    path("receives/", receives.ReceiveListCreateView.as_view(), name="inventory-receives"),
    path(
        "receives/<uuid:receive_id>/",
        receives.ReceiveDetailView.as_view(),
        name="inventory-receive",
    ),
    path(
        "receives/<uuid:receive_id>/void/",
        receives.ReceiveVoidView.as_view(),
        name="inventory-receive-void",
    ),
    # Logistics -> Shipments (Step 3, 2026-12-23).
    path("shipments/", shipments.ShipmentListView.as_view(), name="inventory-shipments"),
    path(
        "packages/<uuid:package_id>/ship/",
        shipments.ShipPackageView.as_view(),
        name="inventory-package-ship",
    ),
    path(
        "shipments/<uuid:shipment_id>/",
        shipments.ShipmentDetailView.as_view(),
        name="inventory-shipment",
    ),
    path(
        "shipments/<uuid:shipment_id>/deliver/",
        shipments.ShipmentDeliverView.as_view(),
        name="inventory-shipment-deliver",
    ),
    # Logistics -> Packaging, and the confirmed orders a package is made from.
    path(
        "sales-orders/packable/",
        packaging.InventoryPackableOrdersView.as_view(),
        name="inventory-packable-orders",
    ),
    path("packages/", packaging.InventoryPackageListView.as_view(), name="inventory-packages"),
    path(
        "packages/<uuid:package_id>/",
        packaging.InventoryPackageDetailView.as_view(),
        name="inventory-package",
    ),
    path(
        "packages/<uuid:package_id>/void/",
        packaging.InventoryPackageVoidView.as_view(),
        name="inventory-package-void",
    ),
]
