/** Server state for MIS (2026-12-21). */

import { useOrgQuery } from "@xpredict/api-client";

import { getDashboard } from "../api/mis";
import { misKeys } from "../api/keys";

export function useMisDashboard() {
  return useOrgQuery({
    key: misKeys.dashboard(),
    queryFn: (orgSlug) => getDashboard(orgSlug),
  });
}
