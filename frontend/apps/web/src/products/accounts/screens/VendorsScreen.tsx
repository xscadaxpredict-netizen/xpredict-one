import { useShellContext } from "../../../shell/context";
import { VendorsScreen as DmsVendorsScreen } from "../../dms/purchase/screens/VendorsScreen";

export function VendorsScreen() {
  const { membership } = useShellContext();
  return (
    <DmsVendorsScreen
      basePath={`/${membership.org_slug}/accounts/payables/vendors`}
      ordersPath={`/${membership.org_slug}/accounts/payables/purchase-orders`}
    />
  );
}
