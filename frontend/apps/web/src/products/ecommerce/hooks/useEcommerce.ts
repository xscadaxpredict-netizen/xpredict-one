import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import type { DateRange } from "../../../shared/components/PeriodFilter";
import { purchaseKeys } from "../../dms/purchase/api/keys";
import { fetchEcommerceDashboard } from "../api/dashboard";
import { fetchMyOrders, fetchStoreCatalog, placeStoreOrder } from "../api/ecommerce";
import { ecommerceKeys } from "../api/keys";
import type { StoreCheckoutInput } from "../api/types";

/** Always asked again on opening: orders and stock change in other apps too. */
export function useEcommerceDashboard(range: DateRange) {
  return useOrgQuery({
    key: ecommerceKeys.dashboard(range.from, range.to),
    queryFn: (orgSlug) => fetchEcommerceDashboard(orgSlug, range),
    staleTime: 0,
  });
}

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
