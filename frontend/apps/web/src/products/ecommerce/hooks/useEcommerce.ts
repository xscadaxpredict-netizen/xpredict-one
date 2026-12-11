import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { purchaseKeys } from "../../dms/purchase/api/keys";
import { fetchMyOrders, fetchStoreCatalog, placeStoreOrder } from "../api/ecommerce";
import { ecommerceKeys } from "../api/keys";
import type { StoreCheckoutInput } from "../api/types";

export function useStoreCatalog() {
  return useOrgQuery({
    key: ecommerceKeys.catalog(),
    queryFn: (orgSlug) => fetchStoreCatalog(orgSlug),
  });
}

export function useMyOrders() {
  return useOrgQuery({
    key: ecommerceKeys.myOrders(),
    queryFn: (orgSlug) => fetchMyOrders(orgSlug),
  });
}

export function usePlaceStoreOrder() {
  return useOrgMutation({
    mutationFn: (orgSlug, payload: StoreCheckoutInput) => placeStoreOrder(orgSlug, payload),
    invalidates: [ecommerceKeys.myOrders(), purchaseKeys.orders()],
  });
}
