import { useShellContext } from "../../../shell/context";
import { VendorsScreen as DmsVendorsScreen } from "../../dms/purchase/screens/VendorsScreen";

export function VendorsScreen() {
  const { membership } = useShellContext();
  return (
    <DmsVendorsScreen
      basePath={`/${membership.org_slug}/procurement/suppliers/vendors`}
      ordersPath={`/${membership.org_slug}/procurement/buying/orders`}
    />
  );
}
