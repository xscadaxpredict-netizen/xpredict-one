import { useShellContext } from "../../../shell/context";
import { InvoiceFormScreen as DmsInvoiceFormScreen } from "../../dms/sales/screens/InvoiceFormScreen";

export function InvoiceFormScreen() {
  const { membership } = useShellContext();
  return <DmsInvoiceFormScreen invoicesPath={`/${membership.org_slug}/accounts/sales/invoices`} />;
}
