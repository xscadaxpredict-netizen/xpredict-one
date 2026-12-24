import { Navigate } from "react-router-dom";
import { ModuleRoutes, type ModuleRoute } from "../../shell/routing";
import { ModulePlaceholderScreen } from "../../shell/screens/ModulePlaceholderScreen";
import { ItemFormScreen } from "./screens/ItemFormScreen";
import { ItemsScreen } from "./screens/ItemsScreen";
import { PackageFormScreen } from "./screens/PackageFormScreen";
import { PackagesScreen } from "./screens/PackagesScreen";
import { AdjustmentFormScreen } from "./screens/AdjustmentFormScreen";
import { AdjustmentsScreen } from "./screens/AdjustmentsScreen";
import { InventoryHomeScreen } from "./screens/InventoryHomeScreen";
import { ReceiveFormScreen } from "./screens/ReceiveFormScreen";
import { ReceivesScreen } from "./screens/ReceivesScreen";
import { ShipmentsScreen } from "./screens/ShipmentsScreen";
import { StockSummaryScreen } from "./screens/StockSummaryScreen";
import { StockLedgerScreen } from "./screens/StockLedgerScreen";
import InventorySettingsRoutes from "./settings/InventorySettingsRoutes";

const routes: ModuleRoute[] = [
  { path: "dashboard", module: null, element: <InventoryHomeScreen /> },
  // Catalog: Items (mirrored from DMS)
  { path: "catalog/items", module: null, element: <ItemsScreen /> },
  { path: "catalog/items/new", module: null, element: <ItemFormScreen /> },
  { path: "catalog/items/:itemId", module: null, element: <ItemsScreen /> },
  { path: "catalog/items/:itemId/edit", module: null, element: <ItemFormScreen /> },

  {
    path: "catalog/kits",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="Kits"
        description="Bundled machine kits, accessories, and bills of materials will appear here."
        actionLabel="New Kit"
      />
    ),
  },
  // Stock (Step 1, 2026-12-22).
  // Stock On Hand became Items' stock columns (the owner, 2026-12-22); old links land there.
  { path: "stock/on-hand", module: null, element: <Navigate to="../catalog/items" replace /> },
  { path: "stock/ledger", module: null, element: <StockLedgerScreen /> },
  { path: "stock/adjustments", module: null, element: <AdjustmentsScreen /> },
  { path: "stock/adjustments/new", module: null, element: <AdjustmentFormScreen /> },
  { path: "stock/adjustments/:adjustmentId", module: null, element: <AdjustmentsScreen /> },
  {
    path: "stock/adjustments/:adjustmentId/edit",
    module: null,
    element: <AdjustmentFormScreen />,
  },
  // Inbound: goods from vendors (Step 2, 2026-12-23).
  { path: "inbound/receives", module: null, element: <ReceivesScreen /> },
  { path: "inbound/receives/new", module: null, element: <ReceiveFormScreen /> },
  { path: "inbound/receives/:receiveId", module: null, element: <ReceivesScreen /> },
  // Logistics: Packaging (mirrored from DMS)
  { path: "logistics/packages", module: null, element: <PackagesScreen /> },
  { path: "logistics/packages/new", module: null, element: <PackageFormScreen /> },
  { path: "logistics/packages/:packageId", module: null, element: <PackagesScreen /> },

  { path: "logistics/shipments", module: null, element: <ShipmentsScreen /> },
  // Reports (Step 4, 2026-12-23).
  { path: "reports/stock-summary", module: null, element: <StockSummaryScreen /> },
  { path: "settings/*", module: null, element: <InventorySettingsRoutes /> },
];

export default function InventoryRoutes() {
  return <ModuleRoutes routes={routes} />;
}
