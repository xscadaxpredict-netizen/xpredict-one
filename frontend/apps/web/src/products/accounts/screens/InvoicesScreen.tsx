import { useShellContext } from "../../../shell/context";
import { InvoicesScreen as DmsInvoicesScreen } from "../../dms/sales/screens/InvoicesScreen";

export function InvoicesScreen() {
  const { membership } = useShellContext();
  return (
    <DmsInvoicesScreen
      basePath={`/${membership.org_slug}/accounts/sales/invoices`}
      paymentsPath={`/${membership.org_slug}/accounts/sales/payments`}
    />
  );
}
