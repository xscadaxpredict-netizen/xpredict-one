import { useShellContext } from "../../../shell/context";
import { SalesOrdersScreen as DmsSalesOrdersScreen } from "../../dms/sales/screens/SalesOrdersScreen";

export function SalesOrdersScreen() {
  const { membership } = useShellContext();
  return (
    <DmsSalesOrdersScreen
      basePath={`/${membership.org_slug}/accounts/sales/orders`}
      invoicesPath={`/${membership.org_slug}/accounts/sales/invoices`}
    />
  );
}
