import { Route, Routes, Navigate } from "react-router-dom";
import { useShellContext } from "../../../shell/context";

/** Old bookmarks and links: the per-module dashboard now lives in Home -> Dashboard. */
function ToConsolidatedDashboard({ view }: { view: string }) {
  const { membership } = useShellContext();
  return <Navigate to={`/${membership.org_slug}/dms/dashboard?view=${view}`} replace />;
}

/**
 * THE AMC PAGE IS GONE (the owner, 2026-11-26): AMC quotes are made like any
 * quote, and confirmed AMCs are Sales Orders of type AMC. Old links land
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

/**
 * THE OLD SITE SERVICES IS DETACHED (the owner, 2026-12-11): Services (Assets,
 * Requests, Work Orders, Appointments, Service Reports, AMC Plans, Scheduled
 * Maintenance) does its work now. Its screens are no longer reachable; an old
 * link or bookmark lands on the new page that does the same job. Its files
 * stay for now -- other modules still use its pieces (the signature pad, the
 * file cells, the site list).
 */
function ToServices({ page }: { page: string }) {
  const { membership } = useShellContext();
  return <Navigate to={`/${membership.org_slug}/dms/services/${page}`} replace />;
}

export default function SiteServicesRoutes() {
  return (
    <Routes>
      <Route path="dashboard" element={<ToConsolidatedDashboard view="all" />} />
      <Route path="amc" element={<ToAmcOrders />} />
      <Route path="complaints" element={<ToTickets />} />
      <Route path="scheduling" element={<ToServices page="scheduled-maintenance" />} />
      <Route path="reports" element={<ToServices page="service-reports" />} />
      <Route path="*" element={<ToServices page="work-orders" />} />
    </Routes>
  );
}
