import { useShellContext } from "../../../shell/context";
import { ItemsScreen as DmsItemsScreen } from "../../dms/items/ItemsScreen";
import { ItemFormScreen as DmsItemFormScreen } from "../../dms/items/ItemFormScreen";

export function SmsItemsScreen() {
  const { membership } = useShellContext();
  return <DmsItemsScreen basePath={`/${membership.org_slug}/sms/items`} />;
}

export function SmsItemFormScreen() {
  const { membership } = useShellContext();
  return <DmsItemFormScreen basePath={`/${membership.org_slug}/sms/items`} />;
}

export { CustomersScreen } from "../../dms/sales/screens/CustomersScreen";
export { CustomerFormScreen } from "../../dms/sales/screens/CustomerFormScreen";
export { AssetsScreen } from "../services/assets/AssetsScreen";
export { AssetFormScreen } from "../services/assets/AssetFormScreen";
export { RequestsScreen } from "../services/requests/RequestsScreen";
export { RequestFormScreen } from "../services/requests/RequestFormScreen";
export { WorkOrdersScreen } from "../services/work-orders/WorkOrdersScreen";
export { WorkOrderFormScreen } from "../services/work-orders/WorkOrderFormScreen";
export { AppointmentsScreen } from "../services/appointments/AppointmentsScreen";
export { AppointmentFormScreen } from "../services/appointments/AppointmentFormScreen";
export { ServiceReportsScreen } from "../services/service-reports/ServiceReportsScreen";
export { ServiceReportFormScreen } from "../services/service-reports/ServiceReportFormScreen";
export { ServiceReportPdfScreen } from "../services/service-reports/ServiceReportPdfScreen";
export { AmcPlansScreen } from "../services/amc-plans/AmcPlansScreen";
export { AmcPlanFormScreen } from "../services/amc-plans/AmcPlanFormScreen";
export { MaintenanceSchedulesScreen } from "../services/maintenance/MaintenanceSchedulesScreen";
export { MaintenanceFormScreen } from "../services/maintenance/MaintenanceFormScreen";
