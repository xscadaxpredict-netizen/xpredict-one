/**
 * HR (2026-12-21) --- an app of its own, content empty for now. Home and the
 * app's settings (Users & Roles, shared with every app) only; features add
 * their routes here.
 */

import { ModuleRoutes, type ModuleRoute } from "../../shell/routing";
import ProductSettingsRoutes from "../dms/app-settings/ProductSettingsRoutes";
import { HrHomeScreen } from "./screens/HrHomeScreen";

const routes: ModuleRoute[] = [
  { path: "dashboard", module: null, element: <HrHomeScreen /> },
  { path: "settings/*", module: null, element: <ProductSettingsRoutes /> },
];

export default function HrRoutes() {
  return <ModuleRoutes routes={routes} />;
}
