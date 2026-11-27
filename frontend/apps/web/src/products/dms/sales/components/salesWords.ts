/**
 * What Sales's list pages call things, written once: the Enquiries and
 * Quotations lists and their side panels read the same words.
 */

import type { Enquiry, EnquiryStatus, Quotation, QuoteType } from "../api/types";

/** What the Enquiries list and panel call each status. */
export const ENQUIRY_STATUS_LABEL: Record<EnquiryStatus, string> = {
  PENDING: "Pending",
  CONFIRMED: "Confirmed",
  LOST: "Lost",
};

/** A quotation's type, as the Quotations list shows it. */
export const QUOTE_TYPE_LABEL: Record<QuoteType, string> = {
  STANDARD: "Standard Quote",
  AMC: "AMC",
};

/** A quotation's status, plus "ORDER": the quote its enquiry was won on. */
export type QuoteShownStatus = Quotation["status"] | "ORDER";

export const QUOTE_STATUS_LABEL: Record<QuoteShownStatus, string> = {
  DRAFT: "Draft",
  QUOTE_SENT: "Sent",
  CONFIRMED: "Confirmed",
  REJECTED: "Rejected",
  EXPIRED: "Expired",
  ORDER: "Order confirmed",
};

/** The quote the enquiry was won on reads "Order confirmed", whatever its own status. */
export function quoteShownStatus(quote: Quotation, enquiry: Enquiry): QuoteShownStatus {
  return enquiry.confirmed_quote_id === quote.id ? "ORDER" : quote.status;
}

/**
 * ONE "Confirm" FOR EVERY QUOTE (the owner, 2026-11-26): the confirmed order
 * takes the quote's type. Offered while the quote is not confirmed and:
 * - a Quotation or Spares quote: its enquiry is not won yet (it confirms the order);
 * - an AMC: it is raised on a confirmed order (it becomes that order's AMC
 *   contract, with its own OC number). An AMC on an open enquiry cannot be
 *   confirmed yet -- the server refuses it, so it is not offered.
 */
export function canConfirmQuote(quote: Quotation, enquiry: Enquiry): boolean {
  if (quote.status === "CONFIRMED" || enquiry.confirmed_quote_id === quote.id) return false;
  if (quote.type === "AMC") return Boolean(quote.site_id);
  return enquiry.status !== "CONFIRMED";
}

/**
 * The OC number to SHOW for a quote: only while it is confirmed. An AMC keeps
 * its number through Unconfirm (the server holds it, so confirming it again
 * reuses it rather than using up a new one), but an unconfirmed quote is not
 * an order and shows none -- as a machine quote shows none (the owner,
 * 2026-11-26).
 */
export function shownOcNumber(quote: Quotation): string | null {
  return quote.status === "CONFIRMED" ? (quote.oc_number ?? null) : null;
}

/** Rupees, Indian grouping: ₹1,25,000. */
export function money(value: number | string | undefined | null): string {
  return `₹${Number(value ?? 0).toLocaleString("en-IN")}`;
}
