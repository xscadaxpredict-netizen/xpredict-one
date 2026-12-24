import type { ReactElement } from "react";
import { Route, Routes, Navigate, useLocation } from "react-router-dom";
import { allows, useAccess, type Gate } from "../../../shell/access";
import { useShellContext } from "../../../shell/context";
import { NotFoundRoute } from "../../../shell/routing";
import { CustomersScreen } from "./screens/CustomersScreen";
import { CustomerFormScreen } from "./screens/CustomerFormScreen";
import { EnquiryListScreen } from "./screens/EnquiryListScreen";
import { EnquiryFormScreen } from "./screens/EnquiryFormScreen";
import { SalesOrdersScreen } from "./screens/SalesOrdersScreen";
import { SalesOrderFormScreen } from "./screens/SalesOrderFormScreen";
import { QuotationsScreen } from "./screens/QuotationsScreen";
import { QuoteFormScreen } from "./screens/QuoteFormScreen";
import { TechnoCommercialScreen } from "./screens/TechnoCommercialScreen";
import { SalesLayout } from "./screens/SalesLayout";

/**
 * INVOICES, PAYMENTS RECEIVED AND COMMISSIONS ARE ACCOUNTS', PACKAGING IS
 * INVENTORY'S (the owner, 2026-12-17: "remove them from DMS"). An old DMS link
 * opens the same page there, the rest of the address kept (`/new?order=...` too).
 */
const MOVED_OUT: Record<string, string> = {
  invoices: "accounts/sales/invoices",
  payments: "accounts/sales/payments",
  commissions: "accounts/payouts/commissions",
  packages: "inventory/logistics/packages",
};

function ToNewHome({ from }: { from: string }) {
  const { membership } = useShellContext();
  const { pathname, search } = useLocation();
  const rest = pathname.split(`/dms/sales/${from}`)[1] ?? "";
  return <Navigate to={`/${membership.org_slug}/${MOVED_OUT[from]}${rest}${search}`} replace />;
}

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
  // CUSTOMERS, Zoho Inventory's kind (2026-12-01): contact persons live inside them.
  { path: "customers", section: "customer", element: <CustomersScreen /> },
  // New Customer and Edit are their own page (the owner, 2026-12-01).
  { path: "customers/new", section: "customer", element: <CustomerFormScreen /> },
  { path: "customers/:customerId/edit", section: "customer", element: <CustomerFormScreen /> },
  { path: "customers/:customerId", section: "customer", element: <CustomersScreen /> },
  { path: "enquiries", section: "enquiry", element: <EnquiryListScreen /> },
  { path: "enquiries/new", section: "enquiry", element: <EnquiryFormScreen /> },
  { path: "enquiries/:enquiryId/edit", section: "enquiry", element: <EnquiryFormScreen /> },
  { path: "enquiries/:enquiryId", section: "enquiry", element: <EnquiryListScreen /> },
  { path: "quotations", section: "quotation", element: <QuotationsScreen /> },
  { path: "quotations/new", section: "quotation", element: <QuoteFormScreen /> },
  { path: "quotations/:quoteId/edit", section: "quotation", element: <QuoteFormScreen /> },
  { path: "quotations/:quoteId", section: "quotation", element: <QuotationsScreen /> },
  { path: "orders", section: "order", element: <SalesOrdersScreen /> },
  // New Sales Order: a DIRECT order (2026-12-02). Before `orders/:orderId`.
  { path: "orders/new", section: "order", element: <SalesOrderFormScreen /> },
  { path: "orders/:orderId/edit", section: "order", element: <SalesOrderFormScreen /> },
  { path: "orders/:orderId", section: "order", element: <SalesOrdersScreen /> },
  { path: "techno-commercial", section: "techno_commercial", element: <TechnoCommercialScreen /> },
  {
    path: "techno-commercial/:documentId",
    section: "techno_commercial",
    element: <TechnoCommercialScreen />,
  },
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
        {/* Companies and Contacts became Customers again (2026-12-01): old links still land. */}
        <Route path="companies/*" element={<Navigate to="../customers" replace />} />
        <Route path="contacts/*" element={<Navigate to="../customers" replace />} />
        {Object.keys(MOVED_OUT).map((from) => (
          <Route key={from} path={`${from}/*`} element={<ToNewHome from={from} />} />
        ))}
        {permitted.map((page) => (
          <Route key={page.path} path={page.path} element={page.element} />
        ))}
        <Route path="*" element={<NotFoundRoute />} />
      </Route>
    </Routes>
  );
}
