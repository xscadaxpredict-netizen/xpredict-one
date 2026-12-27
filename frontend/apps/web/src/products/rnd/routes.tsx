/**
 * Research & Development (2026-12-21) --- an app of its own, content empty for now: Home only, and no
 * settings until it has permissions of its own; features add their routes here.
 */

import { ModuleRoutes, type ModuleRoute } from "../../shell/routing";
import { RndHomeScreen } from "./screens/RndHomeScreen";

const routes: ModuleRoute[] = [
  { path: "dashboard", module: null, element: <RndHomeScreen /> },
];

export default function RndRoutes() {
  return <ModuleRoutes routes={routes} />;
}
