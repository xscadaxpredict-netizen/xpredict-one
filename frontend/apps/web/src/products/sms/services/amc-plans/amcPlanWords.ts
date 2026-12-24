/**
 * The words, paths and date sums of Services -> AMC Plans (2026-12-04), in one
 * place for the list, the panel, the form and the asset screens.
 *
 *   new:  /<org>/sms/services/amc-plans/new?back=…
 *   edit: /<org>/sms/services/amc-plans/<planId>/edit?back=…
 */

import { formatDate } from "../../../../shared/format/date";
import type { AssetAmc } from "../assets/api/assets";
import { servicesUiPrefix } from "../../../../shared/appContext";
import type { AmcFrequency, AmcPlanState, AmcTenure } from "./api/amcPlans";

/** What an AMC type covers, in a few words (the type's `covers_parts`). */
export const coversWord = (coversParts: boolean) =>
  coversParts ? "Labour and parts" : "Labour only";

/** The tenures on offer (the owner, 2026-12-04), in the order the form lists them. */
export const AMC_TENURES: { months: AmcTenure; label: string }[] = [
  { months: 3, label: "3 months" },
  { months: 6, label: "6 months" },
  { months: 9, label: "9 months" },
  { months: 12, label: "1 year" },
  { months: 24, label: "2 years" },
  { months: 36, label: "3 years" },
  { months: 48, label: "4 years" },
  { months: 60, label: "5 years" },
];

export const tenureLabel = (months: number) =>
  AMC_TENURES.find((t) => t.months === months)?.label ?? `${String(months)} months`;

/*
 * THE INTERVAL AND THE VISIT SUMS below are not the AMC plan's any more (the
 * split, 2026-12-07): kept for Scheduled Maintenance, which owns the interval
 * and its visits, until its own screens take them over.
 */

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
 * THE END DATE, as the server works it out (`amc_end_date`): the day before the
 * same date `months` later -- 04 Dec 2026 for 1 year ends 03 Dec 2027. When that
 * date does not exist (31 Jan + 3 months), it runs to that shorter month's end.
 */
export function tenureEnd(start: string, months: number): string {
  if (!start) return "";
  const [y, m, d] = start.split("-").map(Number) as [number, number, number];
  const index = m - 1 + months;
  const year = y + Math.floor(index / 12);
  const month = (index % 12) + 1;
  const last = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const end = d > last ? new Date(Date.UTC(year, month - 1, last)) : new Date(Date.UTC(year, month - 1, d - 1));
  return end.toISOString().slice(0, 10);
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
 * An asset's cover in one line (2026-12-04): "Till 31 Mar 2027", or "From 01 Jan
 * 2027" for a plan not started yet. (How often it is serviced comes back with
 * Scheduled Maintenance -- the split, 2026-12-07.)
 */
export function amcCoverLine(amc: AssetAmc): string {
  return amc.state === "UPCOMING"
    ? `From ${formatDate(amc.start_date)}`
    : `Till ${formatDate(amc.end_date)}`;
}

export function amcPlansPath(orgSlug: string): string {
  return `${servicesUiPrefix(orgSlug)}/services/amc-plans`;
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
  const prefix = `${servicesUiPrefix(orgSlug)}/`;
  if (!value || !value.startsWith(prefix) || value.startsWith("//")) return fallback;
  return value;
}
