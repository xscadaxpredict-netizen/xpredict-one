import { useShellContext } from "../../../shell/context";
import { PurchaseOrderFormScreen as DmsPurchaseOrderFormScreen } from "../../dms/purchase/screens/PurchaseOrderFormScreen";

export function PurchaseOrderFormScreen() {
  const { membership } = useShellContext();
  return (
    <DmsPurchaseOrderFormScreen
      ordersPath={`/${membership.org_slug}/accounts/payables/purchase-orders`}
    />
  );
}
