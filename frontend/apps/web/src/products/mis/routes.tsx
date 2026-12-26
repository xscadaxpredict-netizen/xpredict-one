/**
 * MIS (2026-12-21) --- an app of its own, content empty for now: Home only, and no
 * settings until it has permissions of its own; features add their routes here.
 */

import { ModuleRoutes, type ModuleRoute } from "../../shell/routing";
import { MisHomeScreen } from "./screens/MisHomeScreen";

const routes: ModuleRoute[] = [
  { path: "dashboard", module: null, element: <MisHomeScreen /> },
];

export default function MisRoutes() {
  return <ModuleRoutes routes={routes} />;
}
