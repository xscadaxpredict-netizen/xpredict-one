import { useShellContext } from "../../../shell/context";
import { ItemFormScreen as DmsItemFormScreen } from "../../dms/items/ItemFormScreen";

export function ItemFormScreen() {
  const { membership } = useShellContext();
  return <DmsItemFormScreen basePath={`/${membership.org_slug}/accounts/sales/items`} />;
}
