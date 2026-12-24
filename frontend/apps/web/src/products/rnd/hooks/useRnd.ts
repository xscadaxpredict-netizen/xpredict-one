/** Server state for Research & Development (2026-12-21). */

import { useOrgQuery } from "@xpredict/api-client";

import { getDashboard } from "../api/rnd";
import { rndKeys } from "../api/keys";

export function useRndDashboard() {
  return useOrgQuery({
    key: rndKeys.dashboard(),
    queryFn: (orgSlug) => getDashboard(orgSlug),
  });
}
