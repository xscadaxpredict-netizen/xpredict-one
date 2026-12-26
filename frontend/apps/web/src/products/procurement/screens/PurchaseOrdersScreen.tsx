import { useShellContext } from "../../../shell/context";
import { pathInApp } from "../../../shared/otherApp";
import { PurchaseOrdersScreen as DmsPurchaseOrdersScreen } from "../../dms/purchase/screens/PurchaseOrdersScreen";

export function PurchaseOrdersScreen() {
  const { membership } = useShellContext();
  return (
    <DmsPurchaseOrdersScreen
      basePath={`/${membership.org_slug}/procurement/buying/orders`}
      receivesPath={pathInApp(membership, "inventory", "inbound/receives")}
    />
  );
}
