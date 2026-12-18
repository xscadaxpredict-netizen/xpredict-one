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
  InvoiceStatus,
  PackageStatus,
  PackingStatus,
  PaymentMode,
  PaymentStatus,
  DepositKind,
  Quotation,
  QuotationStatus,
  QuoteType,
  QuoteValidityDays,
  SalesOrderStatus,
} from "../api/types";
import { formatDate } from "../../../../shared/format/date";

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
  INVOICED: "Invoiced",
  PARTIALLY_PAID: "Partially paid",
  PAID: "Paid",
  VOID: "Void",
};

export const INVOICE_STATUS_LABEL: Record<InvoiceStatus, string> = {
  SENT: "Sent",
  PARTIALLY_PAID: "Partially paid",
  PAID: "Paid",
  VOID: "Void",
};

export const PAYMENT_STATUS_LABEL: Record<PaymentStatus, string> = {
  RECORDED: "Recorded",
  VOID: "Void",
};

export const PAYMENT_MODE_LABEL: Record<PaymentMode, string> = {
  BANK_TRANSFER: "Bank transfer (NEFT/RTGS/IMPS)",
  UPI: "UPI",
  CHEQUE: "Cheque",
  CASH: "Cash",
  CARD: "Card",
  OTHER: "Other",
};

export const DEPOSIT_KIND_LABEL: Record<DepositKind, string> = {
  BANK: "Bank account",
  CASH: "Cash in hand",
  UNDEPOSITED_FUNDS: "Undeposited funds",
};

export const PACKAGE_STATUS_LABEL: Record<PackageStatus, string> = {
  PACKED: "Packed",
  VOID: "Void",
};

export const PACKING_STATUS_LABEL: Record<PackingStatus, string> = {
  NOT_APPLICABLE: "—",
  NOT_PACKED: "Not packed",
  PARTIALLY_PACKED: "Partially packed",
  PACKED: "Packed",
};

/** Exact rupees and paise for tax documents: ₹1,25,000.50 (never rounded away). */
export function rupees(value: number | string | undefined | null): string {
  return `₹${Number(value ?? 0).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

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

/** A customer's primary contact person (sent first): who to reach when none is named. */
export function primaryContact(customer: Customer | null | undefined): Contact | null {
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

/**
 * REVISE: a sent or rejected quote with no draft order, on an enquiry not
 * closed -- or with no enquiry at all (2026-12-02).
 */
export function canReviseQuote(quote: Quotation, enquiry: Pick<Enquiry, "status"> | null): boolean {
  return (
    (quote.status === "SENT" || quote.status === "REJECTED") &&
    !quote.sales_order &&
    enquiry?.status !== "CLOSED"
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

// ---- Quote validity (2026-11-30) -------------------------------------------

/** The terms a quote may have, as the form offers them. */
export const VALIDITY_OPTIONS: { value: QuoteValidityDays; label: string }[] = [
  { value: 15, label: "Net 15" },
  { value: 30, label: "Net 30" },
  { value: 45, label: "Net 45" },
  { value: 90, label: "Net 90" },
];

/**
 * The status a quote SHOWS: a Sent quote past its last valid day reads
 * "Expired" -- the server says so (`is_expired`); nothing stores it.
 */
export function quoteStatusKey(quote: Quotation): QuotationStatus | "EXPIRED" {
  return quote.is_expired ? "EXPIRED" : quote.status;
}

export function quoteStatusLabel(quote: Quotation): string {
  return quote.is_expired ? "Expired" : QUOTE_STATUS_LABEL[quote.status];
}

/**
 * A Sent quote's validity in a few words, from the server's `days_left`:
 * "Expires 31 Dec 2026", "Expires today", "Expired 17 Dec 2026". Empty for
 * anything not sent.
 */
export function validityNote(quote: Quotation): string {
  if (quote.days_left === null || quote.days_left === undefined || !quote.valid_until) return "";
  const day = formatDate(quote.valid_until);
  if (quote.days_left < 0) return `Expired ${day}`;
  if (quote.days_left === 0) return "Expires today";
  return `Expires ${day}`;
}
