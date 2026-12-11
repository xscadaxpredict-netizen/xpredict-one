import { useShellContext } from "../../../shell/context";
import { PaymentsScreen as DmsPaymentsScreen } from "../../dms/sales/screens/PaymentsScreen";

export function PaymentsScreen() {
  const { membership } = useShellContext();
  return <DmsPaymentsScreen basePath={`/${membership.org_slug}/accounts/sales/payments`} />;
}
