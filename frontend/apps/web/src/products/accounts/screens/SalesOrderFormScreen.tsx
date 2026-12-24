import { useShellContext } from "../../../shell/context";
import { SalesOrderFormScreen as DmsSalesOrderFormScreen } from "../../dms/sales/screens/SalesOrderFormScreen";
import { StockShortNote } from "../components/StockShortNote";

export function SalesOrderFormScreen() {
  const { membership } = useShellContext();
  return (
    <DmsSalesOrderFormScreen
      ordersPath={`/${membership.org_slug}/accounts/sales/orders`}
      stockNote={(lines, orderId) => (
        <StockShortNote
          kind="order"
          orderId={orderId}
          lines={lines.map((l) => ({
            product_id: l.product_id,
            quantity: l.quantity,
            name: l.item_name || l.description,
          }))}
        />
      )}
    />
  );
}
