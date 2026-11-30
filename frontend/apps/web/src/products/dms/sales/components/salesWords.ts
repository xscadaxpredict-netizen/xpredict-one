/**
 * What Sales's list pages call things, written once: the Enquiries,
 * Quotations and Sales Orders lists and their side panels read the same words.
 */

import type {
  Address,
  Contact,
  Customer,
  EnquiryStatus,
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
