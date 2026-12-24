/** Server state for Administration (2026-12-21). */

import { useOrgQuery } from "@xpredict/api-client";

import { getDashboard } from "../api/administration";
import { administrationKeys } from "../api/keys";

export function useAdministrationDashboard() {
  return useOrgQuery({
    key: administrationKeys.dashboard(),
    queryFn: (orgSlug) => getDashboard(orgSlug),
  });
}
