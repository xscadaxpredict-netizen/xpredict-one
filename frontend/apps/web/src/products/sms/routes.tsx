import { ModuleRoutes, type ModuleRoute } from "../../shell/routing";
import { ModulePlaceholderScreen } from "../../shell/screens/ModulePlaceholderScreen";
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

const routes: ModuleRoute[] = [
  {
    path: "dashboard",
    module: null,
    element: (
      <ModulePlaceholderScreen
        title="Service Management System"
        description="Installed assets, service requests, work orders, appointments, reports, AMC plans, and scheduled maintenance."
      />
    ),
  },
  // Items
  { path: "items", module: null, element: <SmsItemsScreen /> },
  { path: "items/new", module: null, element: <SmsItemFormScreen /> },
  { path: "items/:itemId/edit", module: null, element: <SmsItemFormScreen /> },
  { path: "items/:itemId", module: null, element: <SmsItemsScreen /> },
  // Customers
  { path: "customers", module: null, element: <CustomersScreen /> },
  { path: "customers/new", module: null, element: <CustomerFormScreen /> },
  { path: "customers/:customerId/edit", module: null, element: <CustomerFormScreen /> },
  { path: "customers/:customerId", module: null, element: <CustomersScreen /> },
  // Assets
  { path: "services/assets", module: null, element: <AssetsScreen /> },
  { path: "services/assets/new", module: null, element: <AssetFormScreen /> },
  { path: "services/assets/:assetId/edit", module: null, element: <AssetFormScreen /> },
  { path: "services/assets/:assetId", module: null, element: <AssetsScreen /> },
  // Requests
  { path: "services/requests", module: null, element: <RequestsScreen /> },
  { path: "services/requests/new", module: null, element: <RequestFormScreen /> },
  { path: "services/requests/:requestId/edit", module: null, element: <RequestFormScreen /> },
  { path: "services/requests/:requestId", module: null, element: <RequestsScreen /> },
  // Work Orders
  { path: "services/work-orders", module: null, element: <WorkOrdersScreen /> },
  { path: "services/work-orders/new", module: null, element: <WorkOrderFormScreen /> },
  { path: "services/work-orders/:workOrderId/edit", module: null, element: <WorkOrderFormScreen /> },
  { path: "services/work-orders/:workOrderId", module: null, element: <WorkOrdersScreen /> },
  // Service Appointments
  { path: "services/appointments", module: null, element: <AppointmentsScreen /> },
  { path: "services/appointments/new", module: null, element: <AppointmentFormScreen /> },
  { path: "services/appointments/:appointmentId/edit", module: null, element: <AppointmentFormScreen /> },
  { path: "services/appointments/:appointmentId", module: null, element: <AppointmentsScreen /> },
  // Service Reports
  { path: "services/service-reports", module: null, element: <ServiceReportsScreen /> },
  { path: "services/service-reports/:reportId/edit", module: null, element: <ServiceReportFormScreen /> },
  { path: "services/service-reports/:reportId/pdf", module: null, element: <ServiceReportPdfScreen /> },
  { path: "services/service-reports/:reportId", module: null, element: <ServiceReportsScreen /> },
  // AMC Plans
  { path: "services/amc-plans", module: null, element: <AmcPlansScreen /> },
  { path: "services/amc-plans/new", module: null, element: <AmcPlanFormScreen /> },
  { path: "services/amc-plans/:planId/edit", module: null, element: <AmcPlanFormScreen /> },
  { path: "services/amc-plans/:planId", module: null, element: <AmcPlansScreen /> },
  // Scheduled Maintenance
  { path: "services/scheduled-maintenance", module: null, element: <MaintenanceSchedulesScreen /> },
  { path: "services/scheduled-maintenance/new", module: null, element: <MaintenanceFormScreen /> },
  { path: "services/scheduled-maintenance/:scheduleId/edit", module: null, element: <MaintenanceFormScreen /> },
  { path: "services/scheduled-maintenance/:scheduleId", module: null, element: <MaintenanceSchedulesScreen /> },
  { path: "settings/*", module: null, element: <SmsSettingsRoutes /> },
];

export default function SmsRoutes() {
  return <ModuleRoutes routes={routes} />;
}
