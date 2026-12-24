/**
 * SERVICES -> AMC PLANS -- THE CONTRACT ONLY (the owner, 2026-12-04; split
 * 2026-12-07): a customer, one or more of its assets, the type and the period
 * (a start date and a tenure; the end worked out). How often each asset is
 * serviced, its visits and what they do are SCHEDULED MAINTENANCE's.
 *
 *   GET    site-services/amc-plans/                  the list (amc_plan.view)
 *   POST   site-services/amc-plans/                  a new one (amc_plan.create)
 *   GET    site-services/amc-plans/<id>/             one plan
 *   PATCH  site-services/amc-plans/<id>/             Edit (amc_plan.update), live ones only
 *   DELETE site-services/amc-plans/<id>/             Delete (amc_plan.delete)
 *   POST   site-services/amc-plans/<id>/status/      CANCELLED (amc_plan.cancel, a reason) or
 *                                                    ACTIVE = take back (amc_plan.update)
 *   GET    site-services/amc-plans/choices/<customer|asset|type>/   the form's pickers
 *                                                    (`type`: ACTIVE AMC types, with clauses)
 */

import { request } from "../../../../../shared/api/request";
import { servicesApiPrefix } from "../../../../../shared/appContext";
import type {
  AmcClause,
  AmcTypeDocument,
  AmcTypeRecord,
} from "../../../../dms/settings/amc-types/amcTypes";
import type { CustomerChoice, Named } from "../../assets/api/assets";
import type { RequestAssetChoice, RequestAssetSummary } from "../../requests/api/requests";

/**
 * How often a visit is due -- not on the plan any more (the split, 2026-12-07);
 * kept for Scheduled Maintenance, which owns the interval.
 */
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

export interface AmcPlanHistoryEntry {
  at: string;
  by: string;
  by_name: string;
  to: AmcPlanStatus;
  from?: AmcPlanStatus;
  reason?: string;
}

export interface AmcPlan {
  owner?: { id: string; name: string } | null;
  id: string;
  amc_no: string;
  customer: Named;
  party_name: string;
  assets: RequestAssetSummary[];
  /** The organisation's own AMC type (2026-12-07). */
  plan_type: { id: string; name: string; covers_parts: boolean; is_active: boolean };
  /** The plan's OWN clauses, copied from its type when made. */
  clauses: AmcClause[];
  /** The TYPE's documents (read from it). */
  documents: AmcTypeDocument[];
  start_date: string;
  tenure_months: AmcTenure;
  /** Worked out by the server from the start and the tenure; never sent. */
  end_date: string;
  notes: string;
  status: AmcPlanStatus;
  state: AmcPlanState;
  cancelled_at: string | null;
  cancel_reason: string;
  history: AmcPlanHistoryEntry[];
  territory_id: string;
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

/** What New / Edit AMC Plan sends. `asset_ids` replaces the list. */
export interface AmcPlanInput {
  owner_user_id?: string | null;
  customer_id: string | null;
  asset_ids: string[];
  plan_type_id: string | null;
  /** The plan's clauses: the type's, as edited on the form. */
  clauses: string[];
  start_date: string | null;
  tenure_months: AmcTenure;
  notes: string;
}

const base = (orgSlug: string) => `${servicesApiPrefix(orgSlug)}/amc-plans`;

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

/**
 * The ACTIVE AMC types, with their clauses (a new plan copies them) -- those
 * filed at the plan's territory or above it (2026-12-08): an existing plan's
 * (`planId`, Edit), else where a new plan from this person is filed.
 */
export function fetchAmcTypeChoices(
  orgSlug: string,
  planId: string | null = null,
): Promise<AmcTypeRecord[]> {
  const query = planId ? `?${new URLSearchParams({ plan_id: planId }).toString()}` : "";
  return request<AmcTypeRecord[]>(`${base(orgSlug)}/choices/type/${query}`);
}

/** The customer's active assets. */
export function fetchAmcAssetChoices(
  orgSlug: string,
  customerId: string,
): Promise<RequestAssetChoice[]> {
  const query = new URLSearchParams({ customer_id: customerId });
  return request<RequestAssetChoice[]>(`${base(orgSlug)}/choices/asset/?${query.toString()}`);
}
