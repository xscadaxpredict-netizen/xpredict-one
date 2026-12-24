/**
 * DATE + COMPANY FILTER for the money pages (the owner, 2026-12-16: "filter
 * and view date wise, company wise"). A period (This month, This financial
 * year, Custom ...) and, when given, a company -- built from the records the
 * page already holds, so there is nothing to fetch. Pages filter on the client,
 * as their status filters already do.
 */

import { useState } from "react";
import { ChevronDownIcon } from "lucide-react";
import { listPageStyles as listStyles } from "@xpredict/ui";

import styles from "./PeriodFilter.module.css";

export type Period =
  | "all"
  | "today"
  | "this_month"
  | "last_month"
  | "this_quarter"
  | "this_fy"
  | "last_fy"
  | "custom";

export const PERIODS: readonly { value: Period; label: string }[] = [
  { value: "all", label: "All dates" },
  { value: "today", label: "Today" },
  { value: "this_month", label: "This month" },
  { value: "last_month", label: "Last month" },
  { value: "this_quarter", label: "This quarter" },
  { value: "this_fy", label: "This financial year" },
  { value: "last_fy", label: "Last financial year" },
  { value: "custom", label: "Custom range" },
];

export interface PeriodState {
  period: Period;
  from: string;
  to: string;
  company: string;
}

export interface DateRange {
  from?: string;
  to?: string;
}

const iso = (d: Date) =>
  `${String(d.getFullYear())}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

/** The dates a period covers, both ends included; `today` is for tests. */
export function periodRange(state: PeriodState, today: Date = new Date()): DateRange {
  const y = today.getFullYear();
  const m = today.getMonth();
  // India's financial year: 1 April to 31 March.
  const fyStart = m >= 3 ? y : y - 1;
  switch (state.period) {
    case "all":
      return {};
    case "today":
      return { from: iso(today), to: iso(today) };
    case "this_month":
      return { from: iso(new Date(y, m, 1)), to: iso(new Date(y, m + 1, 0)) };
    case "last_month":
      return { from: iso(new Date(y, m - 1, 1)), to: iso(new Date(y, m, 0)) };
    case "this_quarter": {
      const q = Math.floor(m / 3) * 3;
      return { from: iso(new Date(y, q, 1)), to: iso(new Date(y, q + 3, 0)) };
    }
    case "this_fy":
      return { from: iso(new Date(fyStart, 3, 1)), to: iso(new Date(fyStart + 1, 2, 31)) };
    case "last_fy":
      return { from: iso(new Date(fyStart - 1, 3, 1)), to: iso(new Date(fyStart, 2, 31)) };
    case "custom":
      return { from: state.from || undefined, to: state.to || undefined };
  }
}

/** The range as `?from=&to=`, "" when there is none. */
export function rangeQuery(range: DateRange): string {
  const query = new URLSearchParams();
  if (range.from) query.set("from", range.from);
  if (range.to) query.set("to", range.to);
  const text = query.toString();
  return text ? `?${text}` : "";
}

/** Is an ISO date (YYYY-MM-DD, or a timestamp) inside the range? */
export function inRange(day: string | null | undefined, range: DateRange): boolean {
  if (!range.from && !range.to) return true;
  if (!day) return false;
  const d = day.slice(0, 10);
  if (range.from && d < range.from) return false;
  return !(range.to && d > range.to);
}

/** A company's key: its record's id, else its name (a name-only buyer). */
export function companyKey(id: string | null | undefined, name: string | null | undefined): string {
  return id ? id : `name:${(name ?? "").trim().toLowerCase()}`;
}

/** The company choices for a page: each one its records name, A-Z. */
export function companyOptions<T>(
  records: readonly T[] | undefined,
  pick: (record: T) => { id: string | null | undefined; name: string | null | undefined },
): { value: string; label: string }[] {
  const seen = new Map<string, string>();
  for (const record of records ?? []) {
    const { id, name } = pick(record);
    if (!name?.trim() && !id) continue;
    const key = companyKey(id, name);
    if (!seen.has(key)) seen.set(key, (name ?? "").trim() || "Unnamed");
  }
  return [...seen.entries()]
    .map(([value, label]) => ({ value, label }))
    .sort((a, b) => a.label.localeCompare(b.label));
}

/** The party picker's label and its "all" choice, by what the page lists. */
const PARTY_WORDS: Record<string, [string, string]> = {
  company: ["Company", "All companies"],
  vendor: ["Vendor", "All vendors"],
  agent: ["Agent", "All agents"],
};

export const EMPTY_PERIOD: PeriodState = { period: "all", from: "", to: "", company: "" };

export function usePeriodFilter(initial: Partial<PeriodState> = {}) {
  const [state, setState] = useState<PeriodState>({ ...EMPTY_PERIOD, ...initial });
  const range = periodRange(state);
  return {
    state,
    setState,
    range,
    /** Does a record pass: its date in range and, if one is picked, its company. */
    matches: (day: string | null | undefined, id?: string | null, name?: string | null) =>
      inRange(day, range) && (!state.company || companyKey(id, name) === state.company),
  };
}

export function PeriodFilter({
  id,
  state,
  onChange,
  companies,
  companyLabel = "company",
  hidePeriod = false,
}: {
  id: string;
  state: PeriodState;
  onChange: (next: PeriodState) => void;
  /** Leave out for a page with no company to filter by. */
  companies?: { value: string; label: string }[];
  companyLabel?: string;
  /** Company only: the page already has a period chosen elsewhere. */
  hidePeriod?: boolean;
}) {
  return (
    <div className={styles.group}>
      {!hidePeriod && (
      <div className={listStyles.filter}>
        <label htmlFor={`${id}-period`} className={listStyles.visuallyHidden}>
          Date
        </label>
        <select
          id={`${id}-period`}
          className={listStyles.select}
          value={state.period}
          onChange={(e) => onChange({ ...state, period: e.target.value as Period })}
        >
          {PERIODS.map((p) => (
            <option key={p.value} value={p.value}>
              {p.label}
            </option>
          ))}
        </select>
        <ChevronDownIcon size={16} className={listStyles.chevron} aria-hidden="true" />
      </div>
      )}

      {!hidePeriod && state.period === "custom" && (
        <>
          <label htmlFor={`${id}-from`} className={listStyles.visuallyHidden}>
            From date
          </label>
          <input
            id={`${id}-from`}
            type="date"
            className={styles.date}
            value={state.from}
            max={state.to || undefined}
            onChange={(e) => onChange({ ...state, from: e.target.value })}
          />
          <span className={styles.to} aria-hidden="true">
            to
          </span>
          <label htmlFor={`${id}-to`} className={listStyles.visuallyHidden}>
            To date
          </label>
          <input
            id={`${id}-to`}
            type="date"
            className={styles.date}
            value={state.to}
            min={state.from || undefined}
            onChange={(e) => onChange({ ...state, to: e.target.value })}
          />
        </>
      )}

      {companies && (
        <div className={listStyles.filter}>
          <label htmlFor={`${id}-company`} className={listStyles.visuallyHidden}>
            {PARTY_WORDS[companyLabel]?.[0] ?? "Company"}
          </label>
          <select
            id={`${id}-company`}
            className={`${listStyles.select} ${styles.company}`}
            value={state.company}
            onChange={(e) => onChange({ ...state, company: e.target.value })}
          >
            <option value="">{PARTY_WORDS[companyLabel]?.[1] ?? "All companies"}</option>
            {companies.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </select>
          <ChevronDownIcon size={16} className={listStyles.chevron} aria-hidden="true" />
        </div>
      )}
    </div>
  );
}
