import { useShellContext } from "../../../shell/context";
import { SalesOrderFormScreen as DmsSalesOrderFormScreen } from "../../dms/sales/screens/SalesOrderFormScreen";

export function SalesOrderFormScreen() {
  const { membership } = useShellContext();
  return <DmsSalesOrderFormScreen ordersPath={`/${membership.org_slug}/accounts/sales/orders`} />;
}
