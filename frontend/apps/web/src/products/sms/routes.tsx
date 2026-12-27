import { ModuleRoutes, type ModuleRoute } from "../../shell/routing";
import { UnplacedNotice } from "../../shared/components/UnplacedNotice";
import SmsSettingsRoutes from "./settings/SmsSettingsRoutes";
import {
  AmcPlanFormScreen,
  AmcPlansScreen,
  AppointmentFormScreen,
  AppointmentsScreen,
  AssetFormScreen,
  AssetsScreen,
  CustomerFormScreen,
  CustomersScreen,
  MaintenanceFormScreen,
  MaintenanceSchedulesScreen,
  RequestFormScreen,
  RequestsScreen,
  ServiceReportFormScreen,
  ServiceReportPdfScreen,
  ServiceReportsScreen,
  SmsItemFormScreen,
  SmsItemsScreen,
  WorkOrderFormScreen,
  WorkOrdersScreen,
} from "./screens/ServicesScreens";
import { SmsDashboardScreen } from "./screens/SmsDashboardScreen";

const routes: ModuleRoute[] = [
  {
    path: "dashboard",
    section: "dashboard",
    element: <SmsDashboardScreen />,
  },
  // Items
  { path: "items", section: "item", element: <SmsItemsScreen /> },
  { path: "items/new", section: "item", element: <SmsItemFormScreen /> },
  { path: "items/:itemId/edit", section: "item", element: <SmsItemFormScreen /> },
  { path: "items/:itemId", section: "item", element: <SmsItemsScreen /> },
  // Customers
  { path: "customers", section: "customer", element: <CustomersScreen /> },
  { path: "customers/new", section: "customer", element: <CustomerFormScreen /> },
  { path: "customers/:customerId/edit", section: "customer", element: <CustomerFormScreen /> },
  { path: "customers/:customerId", section: "customer", element: <CustomersScreen /> },
  // Assets
  { path: "services/assets", section: "asset", element: <AssetsScreen /> },
  { path: "services/assets/new", section: "asset", element: <AssetFormScreen /> },
  { path: "services/assets/:assetId/edit", section: "asset", element: <AssetFormScreen /> },
  { path: "services/assets/:assetId", section: "asset", element: <AssetsScreen /> },
  // Requests
  { path: "services/requests", section: "request", element: <RequestsScreen /> },
  { path: "services/requests/new", section: "request", element: <RequestFormScreen /> },
  { path: "services/requests/:requestId/edit", section: "request", element: <RequestFormScreen /> },
  { path: "services/requests/:requestId", section: "request", element: <RequestsScreen /> },
  // Work Orders
  { path: "services/work-orders", section: "work_order", element: <WorkOrdersScreen /> },
  { path: "services/work-orders/new", section: "work_order", element: <WorkOrderFormScreen /> },
  { path: "services/work-orders/:workOrderId/edit", section: "work_order", element: <WorkOrderFormScreen /> },
  { path: "services/work-orders/:workOrderId", section: "work_order", element: <WorkOrdersScreen /> },
  // Service Appointments
  { path: "services/appointments", section: "service_appointment", element: <AppointmentsScreen /> },
  { path: "services/appointments/new", section: "service_appointment", element: <AppointmentFormScreen /> },
  { path: "services/appointments/:appointmentId/edit", section: "service_appointment", element: <AppointmentFormScreen /> },
  { path: "services/appointments/:appointmentId", section: "service_appointment", element: <AppointmentsScreen /> },
  // Service Reports
  { path: "services/service-reports", section: "service_report", element: <ServiceReportsScreen /> },
  { path: "services/service-reports/:reportId/edit", section: "service_report", element: <ServiceReportFormScreen /> },
  { path: "services/service-reports/:reportId/pdf", section: "service_report", element: <ServiceReportPdfScreen /> },
  { path: "services/service-reports/:reportId", section: "service_report", element: <ServiceReportsScreen /> },
  // AMC Plans
  { path: "services/amc-plans", section: "amc_plan", element: <AmcPlansScreen /> },
  { path: "services/amc-plans/new", section: "amc_plan", element: <AmcPlanFormScreen /> },
  { path: "services/amc-plans/:planId/edit", section: "amc_plan", element: <AmcPlanFormScreen /> },
  { path: "services/amc-plans/:planId", section: "amc_plan", element: <AmcPlansScreen /> },
  // Scheduled Maintenance
  { path: "services/scheduled-maintenance", section: "maintenance_schedule", element: <MaintenanceSchedulesScreen /> },
  { path: "services/scheduled-maintenance/new", section: "maintenance_schedule", element: <MaintenanceFormScreen /> },
  { path: "services/scheduled-maintenance/:scheduleId/edit", section: "maintenance_schedule", element: <MaintenanceFormScreen /> },
  { path: "services/scheduled-maintenance/:scheduleId", section: "maintenance_schedule", element: <MaintenanceSchedulesScreen /> },
  // Whether the gear opens, and each page in it, is asked inside.
  { path: "settings/*", module: null, element: <SmsSettingsRoutes /> },
];

export default function SmsRoutes() {
  return (
    <>
      {/* Somebody with no territory in SMS sees empty lists: this says why. */}
      <UnplacedNotice app="sms" name="SMS" />
      <ModuleRoutes routes={routes} />
    </>
  );
}
