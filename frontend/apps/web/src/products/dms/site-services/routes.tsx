import { Route, Routes, Navigate } from "react-router-dom";
import { useShellContext } from "../../../shell/context";
import { SiteServicesLayout } from "./screens/SiteServicesLayout";
import { SchedulingScreen } from "./screens/SchedulingScreen";
import { ServiceReportsScreen } from "./screens/ServiceReportsScreen";
import { WaterReportsScreen } from "./screens/WaterReportsScreen";

/** Old bookmarks and links: the per-module dashboard now lives in Home -> Dashboard. */
function ToConsolidatedDashboard({ view }: { view: string }) {
  const { membership } = useShellContext();
  return <Navigate to={`/${membership.org_slug}/dms/dashboard?view=${view}`} replace />;
}

/**
 * THE AMC PAGE IS GONE (the owner, 2026-11-26): AMC quotes are made like any
 * quote, and confirmed AMCs are Confirmed Orders of type AMC. Old links land
 * there, filtered.
 */
function ToAmcOrders() {
  const { membership } = useShellContext();
  return <Navigate to={`/${membership.org_slug}/dms/sales/orders?type=AMC`} replace />;
}

/** Tickets moved to Installation & Tech Support; old links and bookmarks follow. */
function ToTickets() {
  const { membership } = useShellContext();
  return <Navigate to={`/${membership.org_slug}/dms/tech-support/tickets`} replace />;
}

export default function SiteServicesRoutes() {
  return (
    <Routes>
      <Route path="/" element={<SiteServicesLayout />}>
        <Route index element={<Navigate to="scheduling" replace />} />
        <Route path="dashboard" element={<ToConsolidatedDashboard view="service" />} />
        <Route path="amc" element={<ToAmcOrders />} />
        <Route path="scheduling" element={<SchedulingScreen />} />
        <Route path="reports" element={<ServiceReportsScreen />} />
        <Route path="water" element={<WaterReportsScreen />} />
        <Route path="complaints" element={<ToTickets />} />
      </Route>
    </Routes>
  );
}
