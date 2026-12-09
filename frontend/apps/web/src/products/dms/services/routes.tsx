import type { ReactElement } from "react";
import { Navigate, Route, Routes } from "react-router-dom";

import { allows, useAccess, type Gate } from "../../../shell/access";
import { NotFoundRoute } from "../../../shell/routing";
import { AssetsScreen } from "./assets/AssetsScreen";
import { AssetFormScreen } from "./assets/AssetFormScreen";
import { RequestsScreen } from "./requests/RequestsScreen";
import { RequestFormScreen } from "./requests/RequestFormScreen";
import { WorkOrdersScreen } from "./work-orders/WorkOrdersScreen";
import { WorkOrderFormScreen } from "./work-orders/WorkOrderFormScreen";
import { AppointmentsScreen } from "./appointments/AppointmentsScreen";
import { AppointmentFormScreen } from "./appointments/AppointmentFormScreen";
import { ServiceReportsScreen } from "./service-reports/ServiceReportsScreen";
import { ServiceReportFormScreen } from "./service-reports/ServiceReportFormScreen";
import { ServiceReportPdfScreen } from "./service-reports/ServiceReportPdfScreen";
import { AmcPlansScreen } from "./amc-plans/AmcPlansScreen";
import { AmcPlanFormScreen } from "./amc-plans/AmcPlanFormScreen";
import { MaintenanceSchedulesScreen } from "./maintenance/MaintenanceSchedulesScreen";
import { MaintenanceFormScreen } from "./maintenance/MaintenanceFormScreen";

/**
 * DMS -> SERVICES (the owner, 2026-12-01, rebuilt after Zoho FSM). EACH PAGE
 * IS A SECTION of DMS's tree, opened by its `view` -- like Sales: a page
 * somebody cannot see is not registered, so its address is not-found. Listed
 * in sidebar order (Assets, Requests, Work Orders, Service Appointments,
 * Service Reports, AMC Plans, Scheduled Maintenance): the first one they may see is
 * where `/services` goes. `new` is a fixed segment, so it wins over `:id`.
 * More sub-modules (AMC plans, work orders, visits) join as they are built.
 */
const PAGES: ({ path: string; element: ReactElement } & Gate)[] = [
  { path: "assets", section: "asset", element: <AssetsScreen /> },
  { path: "assets/new", section: "asset", element: <AssetFormScreen /> },
  { path: "assets/:assetId/edit", section: "asset", element: <AssetFormScreen /> },
  { path: "assets/:assetId", section: "asset", element: <AssetsScreen /> },
  { path: "requests", section: "request", element: <RequestsScreen /> },
  { path: "requests/new", section: "request", element: <RequestFormScreen /> },
  { path: "requests/:requestId/edit", section: "request", element: <RequestFormScreen /> },
  { path: "requests/:requestId", section: "request", element: <RequestsScreen /> },
  { path: "work-orders", section: "work_order", element: <WorkOrdersScreen /> },
  { path: "work-orders/new", section: "work_order", element: <WorkOrderFormScreen /> },
  {
    path: "work-orders/:workOrderId/edit",
    section: "work_order",
    element: <WorkOrderFormScreen />,
  },
  { path: "work-orders/:workOrderId", section: "work_order", element: <WorkOrdersScreen /> },
  { path: "appointments", section: "service_appointment", element: <AppointmentsScreen /> },
  {
    path: "appointments/new",
    section: "service_appointment",
    element: <AppointmentFormScreen />,
  },
  {
    path: "appointments/:appointmentId/edit",
    section: "service_appointment",
    element: <AppointmentFormScreen />,
  },
  {
    path: "appointments/:appointmentId",
    section: "service_appointment",
    element: <AppointmentsScreen />,
  },
  // Service reports (2026-12-08): written FROM an appointment, so no `new` page.
  { path: "service-reports", section: "service_report", element: <ServiceReportsScreen /> },
  {
    path: "service-reports/:reportId/edit",
    section: "service_report",
    element: <ServiceReportFormScreen />,
  },
  // View PDF (2026-12-09): the PDF Download PDF gives, page by page.
  {
    path: "service-reports/:reportId/pdf",
    section: "service_report",
    element: <ServiceReportPdfScreen />,
  },
  {
    path: "service-reports/:reportId",
    section: "service_report",
    element: <ServiceReportsScreen />,
  },
  { path: "amc-plans", section: "amc_plan", element: <AmcPlansScreen /> },
  { path: "amc-plans/new", section: "amc_plan", element: <AmcPlanFormScreen /> },
  { path: "amc-plans/:planId/edit", section: "amc_plan", element: <AmcPlanFormScreen /> },
  { path: "amc-plans/:planId", section: "amc_plan", element: <AmcPlansScreen /> },
  {
    path: "scheduled-maintenance",
    section: "maintenance_schedule",
    element: <MaintenanceSchedulesScreen />,
  },
  {
    path: "scheduled-maintenance/new",
    section: "maintenance_schedule",
    element: <MaintenanceFormScreen />,
  },
  {
    path: "scheduled-maintenance/:scheduleId/edit",
    section: "maintenance_schedule",
    element: <MaintenanceFormScreen />,
  },
  {
    path: "scheduled-maintenance/:scheduleId",
    section: "maintenance_schedule",
    element: <MaintenanceSchedulesScreen />,
  },
];

export default function ServicesRoutes() {
  const access = useAccess();
  const permitted = PAGES.filter((page) => allows(access, page));
  const first = permitted.find((page) => !page.path.includes("/"));

  return (
    <Routes>
      <Route index element={first ? <Navigate to={first.path} replace /> : <NotFoundRoute />} />
      {permitted.map((page) => (
        <Route key={page.path} path={page.path} element={page.element} />
      ))}
      <Route path="*" element={<NotFoundRoute />} />
    </Routes>
  );
}
