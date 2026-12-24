/** Server state for HR (2026-12-21). */

import { useOrgQuery } from "@xpredict/api-client";

import { getDashboard } from "../api/hr";
import { hrKeys } from "../api/keys";

export function useHrDashboard() {
  return useOrgQuery({
    key: hrKeys.dashboard(),
    queryFn: (orgSlug) => getDashboard(orgSlug),
  });
}
