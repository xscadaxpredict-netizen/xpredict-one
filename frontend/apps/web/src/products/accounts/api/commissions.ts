/**
 * ACCOUNTS -> PAYOUTS -> COMMISSIONS (moved from DMS, the owner 2026-12-17):
 * agents' commissions and lead fees, and recording what was paid. Accounts' own
 * endpoints (`/accounts/commissions/...`).
 */

import { request } from "../../../shared/api/request";
import type { AgentCommissionRecord } from "../../dms/sales/api/types";

export async function fetchCommissions(orgSlug: string): Promise<AgentCommissionRecord[]> {
  return request<AgentCommissionRecord[]>(`/api/v1/orgs/${orgSlug}/accounts/commissions/`);
}

export async function recordCommissionPayment(
  orgSlug: string,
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
): Promise<{ status: string; payment_ref: string; paid_amount?: number; balance_amount?: number }> {
  const isFormData = payload instanceof FormData;
  return request<{ status: string; payment_ref: string; paid_amount?: number; balance_amount?: number }>(
    `/api/v1/orgs/${orgSlug}/accounts/commissions/record-payment/`,
    {
      method: "POST",
      body: isFormData ? payload : JSON.stringify(payload),
    }
  );
}
