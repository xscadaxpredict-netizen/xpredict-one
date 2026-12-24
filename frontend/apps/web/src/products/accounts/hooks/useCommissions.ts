/** Accounts' commission hooks (moved from DMS, 2026-12-17). */

import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { salesKeys } from "../../dms/sales/api/keys";
import { fetchCommissions, recordCommissionPayment } from "../api/commissions";

export function useCommissions() {
  return useOrgQuery({
    key: salesKeys.commissions(),
    queryFn: (orgSlug) => fetchCommissions(orgSlug),
  });
}

export function useRecordCommissionPayment() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      payload:
        | FormData
        | {
            type: "COMMISSION" | "LEAD_FEE";
            reference_id: string;
            payment_ref: string;
            amount?: number;
            paid_at?: string;
            notes?: string;
          }
    ) => recordCommissionPayment(orgSlug, payload),
    invalidates: [salesKeys.commissions(), salesKeys.enquiryList()],
  });
}
