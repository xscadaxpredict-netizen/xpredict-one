import { useOrgQuery } from "@xpredict/api-client";

import { fetchInventoryItems, fetchInventoryPackages } from "../api/inventory";
import { inventoryKeys } from "../api/keys";

export function useInventoryItems() {
  return useOrgQuery({
    key: inventoryKeys.items(),
    queryFn: (orgSlug) => fetchInventoryItems(orgSlug),
  });
}

export function useInventoryPackages() {
  return useOrgQuery({
    key: inventoryKeys.packages(),
    queryFn: (orgSlug) => fetchInventoryPackages(orgSlug),
  });
}
