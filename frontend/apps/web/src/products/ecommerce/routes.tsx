import { ModuleRoutes, type ModuleRoute } from "../../shell/routing";
import { ModulePlaceholderScreen } from "../../shell/screens/ModulePlaceholderScreen";
import ProductSettingsRoutes from "../dms/app-settings/ProductSettingsRoutes";
import { CatalogScreen } from "./screens/CatalogScreen";
import { MyOrdersScreen } from "./screens/MyOrdersScreen";
import { OrdersScreen } from "./screens/OrdersScreen";

const routes: ModuleRoute[] = [
  {
    path: "dashboard",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="E-commerce Overview"
        description="Storefront revenue, active carts, and purchase orders raised will appear here."
      />
    ),
  },
  {
    path: "stores/catalog",
    module: null,
    element: <CatalogScreen />,
  },
  {
    path: "orders/online-orders",
    module: null,
    element: <MyOrdersScreen />,
  },
  {
    path: "orders/purchase-orders",
    module: null,
    element: <OrdersScreen />,
  },
  {
    path: "portal",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="Customer Portal"
        description="Self-service customer portal features will appear here."
      />
    ),
  },
  { path: "settings/*", module: null, element: <ProductSettingsRoutes /> },
];

export default function EcommerceRoutes() {
  return <ModuleRoutes routes={routes} />;
}
