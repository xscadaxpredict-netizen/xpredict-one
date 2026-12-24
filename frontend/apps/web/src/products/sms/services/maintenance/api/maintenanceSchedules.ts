/**
 * SERVICES -> SCHEDULED MAINTENANCE (the owner, 2026-12-07; the AMC split): a
 * standing instruction under a live AMC plan -- one of its assets, how often,
 * a first visit date, a work order template and an appointment template (NO
 * technician: each visit's appointment is made unassigned).
 *
 * ITS VISITS ARE WORKED OUT BY THE SERVER ON EVERY READ, never stored: each
 * date, and the work order made for it when there is one (named only for
 * somebody who may see that work order).
 *
 * THE DAILY RUN (the owner, 2026-12-08): a Linux timer at 00:30 India time makes
 * each visit's work order and an unassigned appointment TWO DAYS BEFORE its
 * date, in the OWNER's name. A date that passed with nothing made
 * is MISSED (`missed`): never made automatically, a person decides.
 *
 *   GET    site-services/maintenance-schedules/              the list (view)
 *   POST   site-services/maintenance-schedules/              a new one (create)
 *   GET    site-services/maintenance-schedules/<id>/         one schedule
 *   PATCH  site-services/maintenance-schedules/<id>/         Edit (update), Active ones only
 *   DELETE site-services/maintenance-schedules/<id>/         Delete (delete), none made yet
 *   POST   site-services/maintenance-schedules/<id>/status/  CANCELLED (cancel, a reason)
 *                                                            or ACTIVE = take back (update)
 *   POST   site-services/maintenance-schedules/<id>/visits/  a MISSED visit (update):
 *                                                            {date, action: make (on_date) |
 *                                                            skip (reason) | undo_skip}
 *   GET    site-services/maintenance-schedules/choices/<customer|plan|asset|item>/
 *   GET    site-services/maintenance-schedules/choices/owner/?plan_id=   who may be
 *                                                            responsible: placed at the
 *                                                            plan's territory or above
 */

import { request } from "../../../../../shared/api/request";
import { servicesApiPrefix } from "../../../../../shared/appContext";
import type { ProductPreset, QuotationItem } from "../../../../dms/sales/api/types";
import type { AmcFrequency, AmcPlanState } from "../../amc-plans/api/amcPlans";
import type { CustomerChoice, Named } from "../../assets/api/assets";
import type {
  RequestAssetChoice,
  RequestAssetSummary,
  RequestPriority,
  RequestType,
} from "../../requests/api/requests";
import type { WorkOrderStatus } from "../../work-orders/api/workOrders";

export type MaintenanceScheduleStatus = "ACTIVE" | "CANCELLED";

export interface MaintenanceHistoryEntry {
  at: string;
  by: string;
  by_name: string;
  to: MaintenanceScheduleStatus;
  from?: MaintenanceScheduleStatus;
  reason?: string;
  /** Something that happened to one of its visits (2026-12-08); the status did not change. */
  event?: "visit_made_late" | "visit_skipped" | "skip_undone";
}

/**
 * A line of the work order template: THE WORK ORDER'S OWN LINE (the owner,
 * 2026-12-07: "match them"), so the same table shows and edits both. The base
 * price and the total are TODAY's catalogue's; each work order locks its own.
 */
export interface MaintenanceLine extends QuotationItem {
  product_id: string;
  item_name: string;
  line_type: "SERVICE" | "PART";
  total_amount: number;
}

/** One worked-out date, and the work order made for it when there is one. */
export interface MaintenanceVisit {
  date: string;
  made: boolean;
  /** Its date has passed with no work order made: a person decides (Q122). */
  missed: boolean;
  /** Skipped on purpose (2026-12-08): why, who, when. Undo skip takes it back. */
  skipped: { reason: string; by_name: string; at: string } | null;
  /** Null when none is made, or when the person may not see the one that is. */
  work_order: { id: string; wo_no: string; status: WorkOrderStatus } | null;
}

export interface MaintenanceSchedule {
  id: string;
  sm_no: string;
  plan: {
    id: string;
    amc_no: string;
    state: AmcPlanState;
    start_date: string;
    end_date: string;
  };
  customer: Named;
  asset: RequestAssetSummary;
  frequency: AmcFrequency;
  first_visit_date: string;
  summary: string;
  description: string;
  work_type: RequestType;
  priority: RequestPriority;
  /** "HH:MM", or null when the template gives no time. */
  start_time: string | null;
  end_time: string | null;
  appointment_notes: string;
  items: MaintenanceLine[];
  /** The lines' total with tax, at today's catalogue prices. */
  amount: number;
  status: MaintenanceScheduleStatus;
  /** False while it or its plan is cancelled, or the plan has ended. */
  makes_visits: boolean;
  /** The next date, today or later, with no work order yet. */
  next_visit: string | null;
  visits: MaintenanceVisit[];
  cancelled_at: string | null;
  cancel_reason: string;
  history: MaintenanceHistoryEntry[];
  territory_id: string;
  /** The daily run makes each visit's work order in their name. */
  owner: { id: string; name: string } | null;
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

/** A work order line as the table sends it (the base price is ignored: the catalogue's). */
export interface MaintenanceLineInput {
  product_id: string;
  description: string;
  hsn: string;
  unit?: string;
  base_price: number;
  margin: number;
  gst_rate: number;
  quantity: number;
}

/** What New / Edit sends. `items` replaces the lines; plan and asset only on New. */
export interface MaintenanceScheduleInput {
  plan_id: string;
  asset_id: string;
  frequency: AmcFrequency;
  first_visit_date: string | null;
  summary: string;
  description: string;
  work_type: RequestType;
  priority: RequestPriority;
  start_time: string | null;
  end_time: string | null;
  appointment_notes: string;
  items: MaintenanceLineInput[];
  /** Left out: whoever saves it. */
  owner_user_id?: string;
}

/** Somebody who may be a schedule's owner. */
export interface OwnerChoice {
  user_id: string;
  name: string;
  email: string;
}

/** A live plan the form offers. */
export interface MaintenancePlanChoice {
  id: string;
  amc_no: string;
  customer: Named;
  start_date: string;
  end_date: string;
}

const base = (orgSlug: string) =>
  `${servicesApiPrefix(orgSlug)}/maintenance-schedules`;

export function fetchMaintenanceSchedules(orgSlug: string): Promise<MaintenanceSchedule[]> {
  return request<MaintenanceSchedule[]>(`${base(orgSlug)}/`);
}

export function createMaintenanceSchedule(
  orgSlug: string,
  input: MaintenanceScheduleInput,
): Promise<MaintenanceSchedule> {
  return request<MaintenanceSchedule>(`${base(orgSlug)}/`, {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function updateMaintenanceSchedule(
  orgSlug: string,
  scheduleId: string,
  input: Partial<MaintenanceScheduleInput>,
): Promise<MaintenanceSchedule> {
  return request<MaintenanceSchedule>(`${base(orgSlug)}/${scheduleId}/`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export function deleteMaintenanceSchedule(orgSlug: string, scheduleId: string): Promise<void> {
  return request<void>(`${base(orgSlug)}/${scheduleId}/`, { method: "DELETE" });
}

export function setMaintenanceScheduleStatus(
  orgSlug: string,
  scheduleId: string,
  status: MaintenanceScheduleStatus,
  reason = "",
): Promise<MaintenanceSchedule> {
  return request<MaintenanceSchedule>(`${base(orgSlug)}/${scheduleId}/status/`, {
    method: "POST",
    body: JSON.stringify({ status, reason }),
  });
}

/** What a missed visit's action sends (2026-12-08). */
export type MissedVisitAction =
  | { date: string; action: "make"; on_date: string }
  | { date: string; action: "skip"; reason: string }
  | { date: string; action: "undo_skip" };

export function actOnMissedVisit(
  orgSlug: string,
  scheduleId: string,
  body: MissedVisitAction,
): Promise<MaintenanceSchedule> {
  return request<MaintenanceSchedule>(`${base(orgSlug)}/${scheduleId}/visits/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function fetchMaintenanceCustomerChoices(
  orgSlug: string,
  search: string,
): Promise<CustomerChoice[]> {
  const query = new URLSearchParams({ search });
  return request<CustomerChoice[]>(`${base(orgSlug)}/choices/customer/?${query.toString()}`);
}

/** The customer's LIVE plans. */
export function fetchMaintenancePlanChoices(
  orgSlug: string,
  customerId: string,
): Promise<MaintenancePlanChoice[]> {
  const query = new URLSearchParams({ customer_id: customerId });
  return request<MaintenancePlanChoice[]>(`${base(orgSlug)}/choices/plan/?${query.toString()}`);
}

/** The picked plan's assets. */
export function fetchMaintenanceAssetChoices(
  orgSlug: string,
  planId: string,
): Promise<RequestAssetChoice[]> {
  const query = new URLSearchParams({ plan_id: planId });
  return request<RequestAssetChoice[]>(`${base(orgSlug)}/choices/asset/?${query.toString()}`);
}

/** Who may be responsible for a schedule under this plan. */
export function fetchMaintenanceOwnerChoices(
  orgSlug: string,
  planId: string,
): Promise<OwnerChoice[]> {
  const query = new URLSearchParams({ plan_id: planId });
  return request<OwnerChoice[]>(
    `${base(orgSlug)}/choices/owner/?${query.toString()}`,
  );
}

export function fetchMaintenanceItemChoices(
  orgSlug: string,
  territory?: string | null,
): Promise<ProductPreset[]> {
  // R3: only items that fit the schedule's territory.
  const query = territory ? `?territory=${encodeURIComponent(territory)}` : "";
  return request<ProductPreset[]>(`${base(orgSlug)}/choices/item/${query}`);
}
