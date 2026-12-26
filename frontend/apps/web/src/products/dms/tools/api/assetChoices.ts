/** The calculators' asset picker: DMS's own list (2026-12-24), not SMS's. */

import { useOrgQuery } from "@xpredict/api-client";

import { request } from "../../../../shared/api/request";
import type { Address } from "../../sales/api/types";
import { toolsKeys } from "./keys";

export interface AssetChoice {
  id: string;
  name: string;
  serial_number: string | null;
  /** The customer's display name. */
  party_name: string;
  item: { id: string; name: string };
  address: Address;
  installed_on: string | null;
}

export function useAssetChoices() {
  return useOrgQuery({
    key: [...toolsKeys.all(), "asset-choices"],
    queryFn: (orgSlug) =>
      request<AssetChoice[]>(`/api/v1/orgs/${orgSlug}/dms/tools/asset-choices/`),
    // SMS adds machines: read again when a calculator opens.
    staleTime: 0,
  });
}
