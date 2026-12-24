/**
 * Research & Development (2026-12-21) --- an app of its own, content empty for now. Home and the
 * app's settings (Users & Roles, shared with every app) only; features add
 * their routes here.
 */

import { ModuleRoutes, type ModuleRoute } from "../../shell/routing";
import ProductSettingsRoutes from "../dms/app-settings/ProductSettingsRoutes";
import { RndHomeScreen } from "./screens/RndHomeScreen";

const routes: ModuleRoute[] = [
  { path: "dashboard", module: null, element: <RndHomeScreen /> },
  { path: "settings/*", module: null, element: <ProductSettingsRoutes /> },
];

export default function RndRoutes() {
  return <ModuleRoutes routes={routes} />;
}
