import { ModuleRoutes, type ModuleRoute } from "../../shell/routing";
import { HomeScreen } from "./screens/HomeScreen";
import SalesRoutes from "./sales/routes";
import PurchaseRoutes from "./purchase/routes";
import InstallationRoutes from "./installation/routes";
import ItemsRoutes from "./items/routes";
import TechSupportRoutes from "./tech-support/routes";
import ToolsRoutes from "./tools/routes";
import { Navigate, useLocation } from "react-router-dom";

import { useAccess } from "../../shell/access";
import { useShellContext } from "../../shell/context";
import DmsSettingsRoutes from "./app-settings/routes";
import { UnplacedNotice } from "../../shared/components/UnplacedNotice";

/**
 * Load Master Data's old address. It moved behind the gear as DMS settings ->
 * Masters (the owner, 2026-11-25); a bookmark lands on its first page, and
 * anybody but the owner then gets not-found there, as for the rest of the gear.
 */
function MasterDataMoved() {
  const { membership } = useShellContext();
  return <Navigate to={`/${membership.org_slug}/dms/settings/bank-accounts`} replace />;
}

/**
 * DMS's own address, and the old Welcome Hub and Home ones, open Home's Dashboard
 * (the owner, 2026-11-25; addresses `/dms/dashboard` and `/dms/getting-started`
 * since 2026-11-26). The query string comes along, so an old
 * `/dms?view=sales` still lands on the Sales dashboard.
 */
function ToHome() {
  const { membership } = useShellContext();
  const { search } = useLocation();
  // Getting Started is everyone's; the Dashboard needs `dms.dashboard.view`.
  const tab = useAccess().canSee("dashboard") ? "dashboard" : "getting-started";
  return <Navigate to={`/${membership.org_slug}/dms/${tab}${search}`} replace />;
}

/**
 * SERVICES MOVED TO SMS (the owner, 2026-12-16). A bookmark or old link to
 * `/dms/services/<page>` opens the same page in SMS, the rest of the path kept.
 */
function ToSmsServices() {
  const { membership } = useShellContext();
  const { pathname, search } = useLocation();
  const rest = pathname.split("/dms/services/")[1] ?? "work-orders";
  return <Navigate to={`/${membership.org_slug}/sms/services/${rest}${search}`} replace />;
}

const routes: ModuleRoute[] = [
  { path: "", module: null, element: <ToHome /> },
  { path: "welcome", module: null, element: <ToHome /> },
  { path: "home", module: null, element: <ToHome /> },
  { path: "dashboard", section: "dashboard", element: <HomeScreen tab="dashboard" /> },
  { path: "getting-started", module: null, element: <HomeScreen tab="getting-started" /> },
  // Items (2026-11-27): owner only for now (`dms.item.*` held by no role).
  { path: "items/*", section: "item", element: <ItemsRoutes /> },
  { path: "sales/*", module: "sales", element: <SalesRoutes /> },
  { path: "purchase/*", section: "purchase_order", element: <PurchaseRoutes /> },
  // Nothing is stored here yet, so whoever holds DMS may open it. It borrowed
  // Assets' section, which went to SMS (2026-12-24) and hid it from everybody.
  { path: "installation/*", module: null, element: <InstallationRoutes /> },
  // Services lives in SMS only (the owner, 2026-12-16): an old DMS link lands there.
  { path: "services/*", module: null, element: <ToSmsServices /> },
  { path: "tech-support/*", module: "tech-support", element: <TechSupportRoutes /> },
  { path: "tools/*", module: "tools", element: <ToolsRoutes /> },
  { path: "master-data/*", module: null, element: <MasterDataMoved /> },
  // DMS settings (C78): the gate is `canOpenAppSettings()` inside, not a module.
  { path: "settings/*", module: null, element: <DmsSettingsRoutes /> },
];

export default function DmsRoutes() {
  return (
    <>
      {/* Somebody with no territory sees empty lists: this says why (2026-11-24). */}
      <UnplacedNotice app="dms" name="DMS" />
      <ModuleRoutes routes={routes} />
    </>
  );
}


