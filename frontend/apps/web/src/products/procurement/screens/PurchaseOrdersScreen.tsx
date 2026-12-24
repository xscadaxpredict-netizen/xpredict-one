import { useShellContext } from "../../../shell/context";
import { receivesPath } from "../../inventory/receivesPath";
import { PurchaseOrdersScreen as DmsPurchaseOrdersScreen } from "../../dms/purchase/screens/PurchaseOrdersScreen";

export function PurchaseOrdersScreen() {
  const { membership } = useShellContext();
  return (
    <DmsPurchaseOrdersScreen
      basePath={`/${membership.org_slug}/procurement/buying/orders`}
      receivesPath={receivesPath(membership)}
    />
  );
}
