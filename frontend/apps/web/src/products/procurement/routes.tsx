import { ModuleRoutes, type ModuleRoute } from "../../shell/routing";
import { ModulePlaceholderScreen } from "../../shell/screens/ModulePlaceholderScreen";
import ProductSettingsRoutes from "../dms/app-settings/ProductSettingsRoutes";
import { ProcurementDashboardScreen } from "./screens/ProcurementDashboardScreen";
import { PurchaseOrderFormScreen } from "./screens/PurchaseOrderFormScreen";
import { PurchaseOrdersScreen } from "./screens/PurchaseOrdersScreen";
import { ReorderItemsScreen } from "./screens/ReorderItemsScreen";
import { VendorFormScreen } from "./screens/VendorFormScreen";
import { VendorsScreen } from "./screens/VendorsScreen";

const routes: ModuleRoute[] = [
  {
    path: "dashboard",
    module: null,
    element: <ProcurementDashboardScreen />,
  },
  // Suppliers: Vendors (mirrored from DMS)
  { path: "suppliers/vendors", module: null, element: <VendorsScreen /> },
  { path: "suppliers/vendors/new", module: null, element: <VendorFormScreen /> },
  { path: "suppliers/vendors/:vendorId", module: null, element: <VendorsScreen /> },
  { path: "suppliers/vendors/:vendorId/edit", module: null, element: <VendorFormScreen /> },

  {
    path: "buying/indents",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="Purchase Indents"
        description="Internal purchase indents and supplier RFQs will appear here."
        actionLabel="New Indent"
      />
    ),
  },
  { path: "buying/reorder", module: null, element: <ReorderItemsScreen /> },
  // Buying: Purchase Orders (mirrored from DMS)
  { path: "buying/orders", module: null, element: <PurchaseOrdersScreen /> },
  { path: "buying/orders/new", module: null, element: <PurchaseOrderFormScreen /> },
  { path: "buying/orders/:poId", module: null, element: <PurchaseOrdersScreen /> },
  { path: "buying/orders/:poId/edit", module: null, element: <PurchaseOrderFormScreen /> },

  {
    path: "buying/vendor-credits",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="Vendor Credits"
        description="Supplier debit notes and credit adjustments will appear here."
        actionLabel="New Vendor Credit"
      />
    ),
  },
  { path: "settings/*", module: null, element: <ProductSettingsRoutes /> },
];

export default function ProcurementRoutes() {
  return <ModuleRoutes routes={routes} />;
}
