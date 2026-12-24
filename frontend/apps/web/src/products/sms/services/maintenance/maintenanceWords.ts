/**
 * The words and paths of Services -> Scheduled Maintenance (2026-12-07), in one
 * place for the list, the panel, the form and the plan's and asset's panels.
 * The interval list and the visit sums stay in `amcPlanWords` (kept there for
 * this since the split).
 *
 *   list: /<org>/sms/services/scheduled-maintenance
 *   new:  /<org>/sms/services/scheduled-maintenance/new?back=…
 *   edit: /<org>/sms/services/scheduled-maintenance/<scheduleId>/edit?back=…
 */

import { AMC_FREQUENCY_LABEL } from "../amc-plans/amcPlanWords";
import { formatDate } from "../../../../shared/format/date";
import type { MaintenanceSchedule } from "./api/maintenanceSchedules";
import { servicesUiPrefix } from "../../../../shared/appContext";

/** What a schedule's status reads as: Active, Cancelled, or Stopped (its plan ended or cancelled). */
export type MaintenanceShownState = "ACTIVE" | "CANCELLED" | "STOPPED";

export function shownState(schedule: MaintenanceSchedule): MaintenanceShownState {
  if (schedule.status === "CANCELLED") return "CANCELLED";
  return schedule.makes_visits ? "ACTIVE" : "STOPPED";
}

export const SHOWN_STATE_LABEL: Record<MaintenanceShownState, string> = {
  ACTIVE: "Active",
  CANCELLED: "Cancelled",
  STOPPED: "Stopped",
};

/** Why a schedule is Stopped, in plain words. */
export function stoppedWhy(schedule: MaintenanceSchedule): string {
  return schedule.plan.state === "CANCELLED"
    ? `${schedule.plan.amc_no} is cancelled`
    : `${schedule.plan.amc_no} ended ${formatDate(schedule.plan.end_date)}`;
}

/** "Quarterly, from 04 Dec 2026". */
export function howOftenLine(schedule: MaintenanceSchedule): string {
  return `${AMC_FREQUENCY_LABEL[schedule.frequency]}, from ${formatDate(schedule.first_visit_date)}`;
}

/** "10:00 – 13:00", or "" when the template gives no time. */
export function timeWindow(schedule: Pick<MaintenanceSchedule, "start_time" | "end_time">): string {
  if (!schedule.start_time && !schedule.end_time) return "";
  return `${schedule.start_time ?? "…"} – ${schedule.end_time ?? "…"}`;
}

/** Today as `YYYY-MM-DD`, the person's own day. */
export function todayIso(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${String(d.getFullYear())}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** A visit could be deleted only while none is made. */
export const hasMadeVisits = (schedule: MaintenanceSchedule) =>
  schedule.visits.some((visit) => visit.made);

export function maintenancePath(orgSlug: string): string {
  return `${servicesUiPrefix(orgSlug)}/services/scheduled-maintenance`;
}

export function maintenanceFormPath({
  orgSlug,
  scheduleId,
  back,
}: {
  orgSlug: string;
  scheduleId?: string;
  back: string;
}): string {
  const base = maintenancePath(orgSlug);
  const params = new URLSearchParams({ back });
  return `${scheduleId ? `${base}/${scheduleId}/edit` : `${base}/new`}?${params.toString()}`;
}

/** `back` if it is a page of this organisation's DMS, else the Scheduled Maintenance list. */
export function maintenanceBack(value: string | null, orgSlug: string): string {
  const fallback = maintenancePath(orgSlug);
  const prefix = `${servicesUiPrefix(orgSlug)}/`;
  if (!value || !value.startsWith(prefix) || value.startsWith("//")) return fallback;
  return value;
}
