import { useShellContext } from "../../../shell/context";
import { ItemsScreen as DmsItemsScreen } from "../../dms/items/ItemsScreen";
import { ItemStockTab } from "../components/ItemStockTab";
import { StockSummary } from "../components/StockSummary";

/**
 * Inventory -> Items: the shared list with stock (2026-12-22) -- on hand, value, the
 * stock filters, the totals above, and a tracked item's Stock tab. It replaces the
 * separate Stock On Hand page (the owner).
 */
export function ItemsScreen() {
  const { membership } = useShellContext();
  return (
    <DmsItemsScreen
      basePath={`/${membership.org_slug}/inventory/catalog/items`}
      stockTab={(item) => <ItemStockTab itemId={item.id} unit={item.unit} />}
      stockSummary={<StockSummary />}
    />
  );
}
