import { useShellContext } from "../../../shell/context";
import { ItemsScreen as DmsItemsScreen } from "../../dms/items/ItemsScreen";

export function ItemsScreen() {
  const { membership } = useShellContext();
  return <DmsItemsScreen basePath={`/${membership.org_slug}/inventory/catalog/items`} />;
}
