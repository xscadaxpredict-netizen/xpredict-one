import type { ReactElement } from "react";
import { Route, Routes, Navigate } from "react-router-dom";
import { allows, useAccess, type Gate } from "../../../shell/access";
import { useShellContext } from "../../../shell/context";
import { NotFoundRoute } from "../../../shell/routing";
import { CustomersScreen } from "./screens/CustomersScreen";
import { EnquiryListScreen } from "./screens/EnquiryListScreen";
import { EnquiryFormScreen } from "./screens/EnquiryFormScreen";
import { ConfirmedOrdersScreen } from "./screens/ConfirmedOrdersScreen";
import { QuotationsScreen } from "./screens/QuotationsScreen";
import { QuoteFormScreen } from "./screens/QuoteFormScreen";
import { TechnoCommercialScreen } from "./screens/TechnoCommercialScreen";
import { CommissionsScreen } from "./screens/CommissionsScreen";
import { SalesLayout } from "./screens/SalesLayout";

/** Old bookmarks and links: the per-module dashboard now lives in Home -> Dashboard. */
function ToConsolidatedDashboard({ view }: { view: string }) {
  const { membership } = useShellContext();
  return <Navigate to={`/${membership.org_slug}/dms/dashboard?view=${view}`} replace />;
}

/**
 * EACH SALES PAGE IS A SECTION of DMS's tree (`permissions/0029`, 2026-11-28),
 * opened by its `view` -- like the Admin panel's. A page somebody cannot see
 * is not registered at all, so its address is not-found (`ModuleRoutes`'
 * reasoning). Listed in sidebar order: the first one they may see is where
 * `/sales` goes. The New / Edit pages take their list's section; the
 * buttons and the server check the create / update permissions.
 */
const PAGES: ({ path: string; element: ReactElement } & Gate)[] = [
  { path: "customers", section: "customer", element: <CustomersScreen /> },
  { path: "customers/:customerId", section: "customer", element: <CustomersScreen /> },
  { path: "enquiries", section: "enquiry", element: <EnquiryListScreen /> },
  { path: "enquiries/new", section: "enquiry", element: <EnquiryFormScreen /> },
  { path: "enquiries/:enquiryId/edit", section: "enquiry", element: <EnquiryFormScreen /> },
  { path: "enquiries/:enquiryId", section: "enquiry", element: <EnquiryListScreen /> },
  { path: "quotations", section: "quotation", element: <QuotationsScreen /> },
  { path: "quotations/new", section: "quotation", element: <QuoteFormScreen /> },
  { path: "quotations/:quoteId/edit", section: "quotation", element: <QuoteFormScreen /> },
  { path: "quotations/:quoteId", section: "quotation", element: <QuotationsScreen /> },
  { path: "orders", section: "order", element: <ConfirmedOrdersScreen /> },
  { path: "orders/:quoteId", section: "order", element: <ConfirmedOrdersScreen /> },
  { path: "techno-commercial", section: "techno_commercial", element: <TechnoCommercialScreen /> },
  {
    path: "techno-commercial/:documentId",
    section: "techno_commercial",
    element: <TechnoCommercialScreen />,
  },
  { path: "commissions", section: "commission", element: <CommissionsScreen /> },
];

export default function SalesRoutes() {
  const access = useAccess();
  const permitted = PAGES.filter((page) => allows(access, page));
  const first = permitted.find((page) => !page.path.includes("/"));

  return (
    <Routes>
      <Route path="/" element={<SalesLayout />}>
        <Route index element={first ? <Navigate to={first.path} replace /> : <NotFoundRoute />} />
        <Route path="dashboard" element={<ToConsolidatedDashboard view="sales" />} />
        {permitted.map((page) => (
          <Route key={page.path} path={page.path} element={page.element} />
        ))}
        <Route path="*" element={<NotFoundRoute />} />
      </Route>
    </Routes>
  );
}
