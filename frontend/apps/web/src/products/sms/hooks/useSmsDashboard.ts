import { useOrgQuery } from "@xpredict/api-client";

import { fetchSmsDashboard } from "../api/dashboard";

/** Always asked again on opening: every page of the app changes these numbers. */
export function useSmsDashboard() {
  return useOrgQuery({ key: ["sms", "dashboard"], queryFn: fetchSmsDashboard, staleTime: 0 });
}
