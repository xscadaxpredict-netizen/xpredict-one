import { ModuleRoutes, type ModuleRoute } from "../../shell/routing";
import { ModulePlaceholderScreen } from "../../shell/screens/ModulePlaceholderScreen";
import ProductSettingsRoutes from "../dms/app-settings/ProductSettingsRoutes";
import { ItemFormScreen } from "./screens/ItemFormScreen";
import { ItemsScreen } from "./screens/ItemsScreen";
import { PackageFormScreen } from "./screens/PackageFormScreen";
import { PackagesScreen } from "./screens/PackagesScreen";

const routes: ModuleRoute[] = [
  {
    path: "dashboard",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="Inventory Overview"
        description="Stock levels, low-stock alerts, pending dispatches, and inbound receipts will appear here."
      />
    ),
  },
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
  {
    path: "stock/on-hand",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="Stock On Hand"
        description="Real-time available, committed, and reorder quantities will appear here."
      />
    ),
  },
  {
    path: "stock/adjustments",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="Stock Adjustments"
        description="Quantity adjustments, damage write-offs, and inter-warehouse transfers will appear here."
        actionLabel="New Adjustment"
      />
    ),
  },
  {
    path: "inbound/receives",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="Purchase Receives (GRN)"
        description="Goods received notes against supplier purchase orders will appear here."
        actionLabel="New Receive"
      />
    ),
  },
  // Logistics: Packaging (mirrored from DMS)
  { path: "logistics/packages", module: null, element: <PackagesScreen /> },
  { path: "logistics/packages/new", module: null, element: <PackageFormScreen /> },
  { path: "logistics/packages/:packageId", module: null, element: <PackagesScreen /> },

  {
    path: "logistics/shipments",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="Shipments & Delivery"
        description="Dispatched shipments, transporter details, E-Way Bills, and delivery confirmations will appear here."
        actionLabel="New Shipment"
      />
    ),
  },
  { path: "settings/*", module: null, element: <ProductSettingsRoutes /> },
];

export default function InventoryRoutes() {
  return <ModuleRoutes routes={routes} />;
}
