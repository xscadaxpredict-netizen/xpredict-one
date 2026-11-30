/**
 * What Sales's list pages call things, written once: the Enquiries,
 * Quotations and Sales Orders lists and their side panels read the same words.
 */

import type {
  Address,
  Contact,
  Customer,
  Enquiry,
  EnquiryStatus,
  Quotation,
  QuotationStatus,
  QuoteType,
  SalesOrderStatus,
} from "../api/types";

/** What the Enquiries list and panel call each status (2026-11-28). */
export const ENQUIRY_STATUS_LABEL: Record<EnquiryStatus, string> = {
  OPEN: "Open",
  QUOTED: "Quoted",
  CLOSED: "Closed",
  LOST: "Lost",
};

/** A quotation's type, as the lists show it. */
export const QUOTE_TYPE_LABEL: Record<QuoteType, string> = {
  STANDARD: "Standard",
  AMC: "AMC",
};

export const QUOTE_STATUS_LABEL: Record<QuotationStatus, string> = {
  DRAFT: "Draft",
  SENT: "Sent",
  CONFIRMED: "Confirmed",
  REJECTED: "Rejected",
  REVISED: "Revised",
};

export const ORDER_STATUS_LABEL: Record<SalesOrderStatus, string> = {
  DRAFT: "Draft",
  CONFIRMED: "Confirmed",
  VOID: "Void",
};

/** Rupees, Indian grouping: ₹1,25,000. */
export function money(value: number | string | undefined | null): string {
  return `₹${Number(value ?? 0).toLocaleString("en-IN")}`;
}

/** A date as the documents print it: 28 Nov 2026. */
export function longDate(value: string | null | undefined): string {
  if (!value) return "—";
  return new Date(value).toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

/** An address block on one line, blank parts left out: "12 Mill Road, Bengaluru 560058, India". */
export function formatAddress(address: Address | null | undefined): string {
  if (!address) return "";
  const place = [address.city, address.zip_code].filter(Boolean).join(" ");
  return [address.street1, address.street2, place, address.state, address.country]
    .filter(Boolean)
    .join(", ");
}

/** A customer's first contact (the oldest): who to reach when none is named. */
export function firstContact(customer: Customer | null | undefined): Contact | null {
  return customer?.contacts[0] ?? null;
}

// ---- Quote versions (2026-11-30) ---------------------------------------------

/**
 * ONLY A DRAFT IS EDITED: a sent quote is what the customer holds, so changing
 * it is Revise. Nothing with a sales order is edited either.
 */
export function canEditQuote(quote: Quotation): boolean {
  return quote.status === "DRAFT" && !quote.sales_order;
}

/** REVISE: a sent or rejected quote with no draft order, on an enquiry not closed. */
export function canReviseQuote(quote: Quotation, enquiry: Enquiry): boolean {
  return (
    (quote.status === "SENT" || quote.status === "REJECTED") &&
    !quote.sales_order &&
    enquiry.status !== "CLOSED"
  );
}

/** The live version of a quote: anything but one a newer version replaced. */
export function isLatestVersion(quote: Quotation): boolean {
  return quote.status !== "REVISED";
}

/**
 * Every version of the quote `quote` belongs to, original first, found among
 * its enquiry's quotes by following `revised_from_id` both ways.
 */
export function versionsOf(quote: Quotation, quotes: Quotation[]): Quotation[] {
  const byId = new Map(quotes.map((q) => [q.id, q]));
  let original = quote;
  const seen = new Set<string>([quote.id]);
  while (original.revised_from_id) {
    const earlier = byId.get(original.revised_from_id);
    if (!earlier || seen.has(earlier.id)) break;
    seen.add(earlier.id);
    original = earlier;
  }
  const line = [original];
  let current = original;
  for (;;) {
    const next = quotes.find((q) => q.revised_from_id === current.id);
    if (!next || line.includes(next)) break;
    line.push(next);
    current = next;
  }
  return line;
}
