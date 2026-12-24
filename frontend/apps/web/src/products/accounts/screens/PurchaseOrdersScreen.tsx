import { useShellContext } from "../../../shell/context";
import { receivesPath } from "../../inventory/receivesPath";
import { PurchaseOrdersScreen as DmsPurchaseOrdersScreen } from "../../dms/purchase/screens/PurchaseOrdersScreen";

/** Accounts -> Payables -> Purchase Orders (the owner, 2026-12-15): DMS's, plus Create bill. */
export function PurchaseOrdersScreen() {
  const { membership } = useShellContext();
  return (
    <DmsPurchaseOrdersScreen
      basePath={`/${membership.org_slug}/accounts/payables/purchase-orders`}
      billsPath={`/${membership.org_slug}/accounts/payables/bills`}
      receivesPath={receivesPath(membership)}
    />
  );
}
