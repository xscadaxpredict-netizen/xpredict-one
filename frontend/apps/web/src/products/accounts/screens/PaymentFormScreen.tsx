import { useShellContext } from "../../../shell/context";
import { PaymentFormScreen as DmsPaymentFormScreen } from "../../dms/sales/screens/PaymentFormScreen";

export function PaymentFormScreen() {
  const { membership } = useShellContext();
  return (
    <DmsPaymentFormScreen paymentsPath={`/${membership.org_slug}/accounts/sales/payments`} />
  );
}
