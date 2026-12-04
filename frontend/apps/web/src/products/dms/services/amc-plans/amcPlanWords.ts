/**
 * The words, paths and date sums of Services -> AMC Plans (2026-12-04), in one
 * place for the list, the panel, the form and the asset screens.
 *
 *   new:  /<org>/dms/services/amc-plans/new?back=…
 *   edit: /<org>/dms/services/amc-plans/<planId>/edit?back=…
 */

import { formatDate } from "../../shared/format/date";
import type { AssetAmc } from "../assets/api/assets";
import type { AmcFrequency, AmcPlanState, AmcType, AmcVisitStatus } from "./api/amcPlans";

export const AMC_TYPE_LABEL: Record<AmcType, string> = {
  COMPREHENSIVE: "Comprehensive",
  NON_COMPREHENSIVE: "Non-Comprehensive",
};

export const AMC_FREQUENCY_LABEL: Record<AmcFrequency, string> = {
  MONTHLY: "Monthly",
  EVERY_2_MONTHS: "Every 2 months",
  QUARTERLY: "Quarterly",
  EVERY_4_MONTHS: "Every 4 months",
  HALF_YEARLY: "Half-yearly",
  YEARLY: "Yearly",
};

/** How many months apart the visits are (the server's `AMC_FREQUENCY_MONTHS`). */
export const AMC_FREQUENCY_MONTHS: Record<AmcFrequency, number> = {
  MONTHLY: 1,
  EVERY_2_MONTHS: 2,
  QUARTERLY: 3,
  EVERY_4_MONTHS: 4,
  HALF_YEARLY: 6,
  YEARLY: 12,
};

export const AMC_STATE_LABEL: Record<AmcPlanState, string> = {
  UPCOMING: "Upcoming",
  ACTIVE: "Active",
  EXPIRED: "Expired",
  CANCELLED: "Cancelled",
};

export const AMC_VISIT_LABEL: Record<AmcVisitStatus, string> = {
  PLANNED: "Planned",
  DONE: "Done",
  SKIPPED: "Skipped",
};

/** `YYYY-MM-DD` moved on by whole months, clamped to the month's end (31 Jan + 1 = 28 Feb). */
export function addMonths(iso: string, months: number): string {
  const [y, m, d] = iso.split("-").map(Number) as [number, number, number];
  const index = m - 1 + months;
  const year = y + Math.floor(index / 12);
  const month = (index % 12) + 1;
  const last = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${String(year)}-${pad(month)}-${pad(Math.min(d, last))}`;
}

/**
 * THE PLANNED VISITS, as the server works them out (`amc_visit_dates`): the
 * first on the start date, then one every N months COUNTED FROM THE START,
 * inside the period. The form shows them before saving.
 */
export function visitDates(start: string, end: string, frequency: AmcFrequency): string[] {
  if (!start || !end || end < start) return [];
  const step = AMC_FREQUENCY_MONTHS[frequency];
  const dates: string[] = [];
  for (let due = start; due <= end && dates.length < 400; due = addMonths(start, step * dates.length)) {
    dates.push(due);
  }
  return dates;
}

/**
 * An asset's cover in one line (2026-12-04): "Till 31 Mar 2027 · Quarterly", or
 * "From 1 Jan 2027 · Quarterly" for a plan not started yet.
 */
export function amcCoverLine(amc: AssetAmc): string {
  const when =
    amc.state === "UPCOMING" ? `From ${formatDate(amc.start_date)}` : `Till ${formatDate(amc.end_date)}`;
  return `${when} · ${AMC_FREQUENCY_LABEL[amc.frequency]}`;
}

export function amcPlansPath(orgSlug: string): string {
  return `/${orgSlug}/dms/services/amc-plans`;
}

export function amcPlanFormPath({
  orgSlug,
  planId,
  back,
}: {
  orgSlug: string;
  planId?: string;
  back: string;
}): string {
  const base = amcPlansPath(orgSlug);
  const params = new URLSearchParams({ back });
  return `${planId ? `${base}/${planId}/edit` : `${base}/new`}?${params.toString()}`;
}

/** `back` if it is a page of this organisation's DMS, else the AMC Plans list. */
export function amcPlanBack(value: string | null, orgSlug: string): string {
  const fallback = amcPlansPath(orgSlug);
  if (!value || !value.startsWith(`/${orgSlug}/dms/`) || value.startsWith("//")) return fallback;
  return value;
}
