/**
 * The address of the quote form page (the owner, 2026-11-26: a big form is its
 * own page). Every page that creates or edits a quote -- Enquiries, Quotations,
 * Confirmed Orders, AMC -- builds it here, so the search parameters are
 * written once and `QuoteFormScreen` reads the same names.
 *
 *   new:  /<org>/dms/sales/quotations/new?enquiry=…&site=…&types=AMC&back=…
 *   edit: /<org>/dms/sales/quotations/<quoteId>/edit?back=…
 *
 * `back` is where Cancel, the back arrow and a save return to: the page the
 * person came from, so a quote raised on the AMC page goes back to AMC.
 */

import type { QuoteType } from "./api/types";

export interface QuoteFormTarget {
  orgSlug: string;
  /** Editing this quote; left out for a new one. */
  quoteId?: string;
  /** The enquiry the new quote is for, when the page fixes it. */
  enquiryId?: string;
  /** AMC quotes: the confirmed site (OC) the quote is for. */
  siteId?: string;
  /** The types the form may offer; the first is preselected. */
  types?: readonly QuoteType[];
  /** Where to return: usually `location.pathname` of the calling page. */
  back: string;
}

export function quoteFormPath({ orgSlug, quoteId, enquiryId, siteId, types, back }: QuoteFormTarget): string {
  const base = `/${orgSlug}/dms/sales/quotations`;
  const params = new URLSearchParams();
  if (enquiryId) params.set("enquiry", enquiryId);
  if (siteId) params.set("site", siteId);
  if (types && types.length > 0) params.set("types", types.join(","));
  params.set("back", back);
  return `${quoteId ? `${base}/${quoteId}/edit` : `${base}/new`}?${params.toString()}`;
}

const QUOTE_TYPES: readonly QuoteType[] = ["STANDARD", "AMC"];

/** The `types` parameter, keeping only real quote types; undefined means all. */
export function readQuoteTypes(value: string | null): QuoteType[] | undefined {
  const types = (value ?? "")
    .split(",")
    .filter((type): type is QuoteType => (QUOTE_TYPES as readonly string[]).includes(type));
  return types.length > 0 ? types : undefined;
}

/**
 * `back` only if it is a page of THIS organisation's DMS: never somewhere a
 * crafted link chose (an open redirect), never another organisation.
 */
export function safeBack(value: string | null, orgSlug: string): string {
  const fallback = `/${orgSlug}/dms/sales/quotations`;
  if (!value || !value.startsWith(`/${orgSlug}/dms/`) || value.startsWith("//")) return fallback;
  return value;
}
