import { useOrgQuery } from "@xpredict/api-client";

import { procurementKeys } from "../api/keys";
import { fetchProcurementOrders, fetchProcurementVendors } from "../api/procurement";

export function useProcurementOrders() {
  return useOrgQuery({
    key: procurementKeys.orders(),
    queryFn: (orgSlug) => fetchProcurementOrders(orgSlug),
  });
}

export function useProcurementVendors() {
  return useOrgQuery({
    key: procurementKeys.vendors(),
    queryFn: (orgSlug) => fetchProcurementVendors(orgSlug),
  });
}
