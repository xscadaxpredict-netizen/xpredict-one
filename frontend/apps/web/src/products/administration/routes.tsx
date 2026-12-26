/**
 * Administration (2026-12-21) --- an app of its own, content empty for now: Home only, and no
 * settings until it has permissions of its own; features add their routes here.
 */

import { ModuleRoutes, type ModuleRoute } from "../../shell/routing";
import { AdministrationHomeScreen } from "./screens/AdministrationHomeScreen";

const routes: ModuleRoute[] = [
  { path: "dashboard", module: null, element: <AdministrationHomeScreen /> },
];

export default function AdministrationRoutes() {
  return <ModuleRoutes routes={routes} />;
}
