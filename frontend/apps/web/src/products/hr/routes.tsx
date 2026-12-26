/**
 * HR (2026-12-21) --- an app of its own, content empty for now: Home only, and no
 * settings until it has permissions of its own; features add their routes here.
 */

import { ModuleRoutes, type ModuleRoute } from "../../shell/routing";
import { HrHomeScreen } from "./screens/HrHomeScreen";

const routes: ModuleRoute[] = [
  { path: "dashboard", module: null, element: <HrHomeScreen /> },
];

export default function HrRoutes() {
  return <ModuleRoutes routes={routes} />;
}
