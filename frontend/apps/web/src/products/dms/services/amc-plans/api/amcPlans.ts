/**
 * SERVICES -> AMC PLANS (Zoho FSM's Scheduled Maintenance; the owner,
 * 2026-12-04): one maintenance contract -- a customer, one or more of its
 * assets, the type, the period, how often, the services each visit does, and
 * its planned visits.
 *
 *   GET    site-services/amc-plans/                  the list (amc_plan.view)
 *   POST   site-services/amc-plans/                  a new one (amc_plan.create)
 *   GET    site-services/amc-plans/<id>/             one plan
 *   PATCH  site-services/amc-plans/<id>/             Edit (amc_plan.update), live ones only
 *   DELETE site-services/amc-plans/<id>/             Delete (amc_plan.delete), no visit done
 *   POST   site-services/amc-plans/<id>/status/      CANCELLED (amc_plan.cancel, a reason) or
 *                                                    ACTIVE = take back (amc_plan.update)
 *   GET    site-services/amc-plans/choices/<customer|asset|item>/   the form's pickers
 */

import { request } from "../../../shared/api/request";
import type { ProductPreset } from "../../../sales/api/types";
import type { CustomerChoice, Named } from "../../assets/api/assets";
import type { RequestAssetChoice, RequestAssetSummary } from "../../requests/api/requests";

export type AmcType = "COMPREHENSIVE" | "NON_COMPREHENSIVE";
export type AmcFrequency =
  | "MONTHLY"
  | "EVERY_2_MONTHS"
  | "QUARTERLY"
  | "EVERY_4_MONTHS"
  | "HALF_YEARLY"
  | "YEARLY";
/** How long it runs, in months (2026-12-04): 3, 6, 9 months or 1-5 years. */
export type AmcTenure = 3 | 6 | 9 | 12 | 24 | 36 | 48 | 60;
/** Stored. */
export type AmcPlanStatus = "ACTIVE" | "CANCELLED";
/** Worked out by the server on India's date, never stored. */
export type AmcPlanState = "UPCOMING" | "ACTIVE" | "EXPIRED" | "CANCELLED";
export type AmcVisitStatus = "PLANNED" | "DONE" | "SKIPPED";

export interface AmcPlanLine {
  id: string;
  product_id: string | null;
  item_name: string;
  description: string;
  quantity: number;
}

export interface AmcPlanVisit {
  id: string;
  visit_no: number;
  /** `YYYY-MM-DD`. */
  due_date: string;
  status: AmcVisitStatus;
}

export interface AmcPlanHistoryEntry {
  at: string;
  by: string;
  by_name: string;
  to: AmcPlanStatus;
  from?: AmcPlanStatus;
  reason?: string;
}

export interface AmcPlan {
  id: string;
  amc_no: string;
  customer: Named;
  party_name: string;
  assets: RequestAssetSummary[];
  amc_type: AmcType;
  start_date: string;
  tenure_months: AmcTenure;
  /** Worked out by the server from the start and the tenure; never sent. */
  end_date: string;
  frequency: AmcFrequency;
  notes: string;
  items: AmcPlanLine[];
  visits: AmcPlanVisit[];
  status: AmcPlanStatus;
  state: AmcPlanState;
  next_visit: string | null;
  visits_done: number;
  cancelled_at: string | null;
  cancel_reason: string;
  history: AmcPlanHistoryEntry[];
  territory_id: string;
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

/** What New / Edit AMC Plan sends. `asset_ids` and `items` replace their lists. */
export interface AmcPlanInput {
  customer_id: string | null;
  asset_ids: string[];
  amc_type: AmcType;
  start_date: string | null;
  tenure_months: AmcTenure;
  frequency: AmcFrequency;
  notes: string;
  items: { product_id: string; quantity: number; description?: string }[];
}

const base = (orgSlug: string) => `/api/v1/orgs/${orgSlug}/dms/site-services/amc-plans`;

export function fetchAmcPlans(orgSlug: string): Promise<AmcPlan[]> {
  return request<AmcPlan[]>(`${base(orgSlug)}/`);
}

export function createAmcPlan(orgSlug: string, input: AmcPlanInput): Promise<AmcPlan> {
  return request<AmcPlan>(`${base(orgSlug)}/`, { method: "POST", body: JSON.stringify(input) });
}

export function updateAmcPlan(
  orgSlug: string,
  planId: string,
  input: Partial<AmcPlanInput>,
): Promise<AmcPlan> {
  return request<AmcPlan>(`${base(orgSlug)}/${planId}/`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export function deleteAmcPlan(orgSlug: string, planId: string): Promise<void> {
  return request<void>(`${base(orgSlug)}/${planId}/`, { method: "DELETE" });
}

export function setAmcPlanStatus(
  orgSlug: string,
  planId: string,
  status: AmcPlanStatus,
  reason = "",
): Promise<AmcPlan> {
  return request<AmcPlan>(`${base(orgSlug)}/${planId}/status/`, {
    method: "POST",
    body: JSON.stringify({ status, reason }),
  });
}

export function fetchAmcCustomerChoices(
  orgSlug: string,
  search: string,
): Promise<CustomerChoice[]> {
  const query = new URLSearchParams({ search });
  return request<CustomerChoice[]>(`${base(orgSlug)}/choices/customer/?${query.toString()}`);
}

/** The customer's active assets. */
export function fetchAmcAssetChoices(
  orgSlug: string,
  customerId: string,
): Promise<RequestAssetChoice[]> {
  const query = new URLSearchParams({ customer_id: customerId });
  return request<RequestAssetChoice[]>(`${base(orgSlug)}/choices/asset/?${query.toString()}`);
}

/** The services and parts a visit may do. */
export function fetchAmcItemChoices(orgSlug: string): Promise<ProductPreset[]> {
  return request<ProductPreset[]>(`${base(orgSlug)}/choices/item/`);
}
