/**
 * The quote list a Sales test's server would send (2026-12-09): every quote of
 * the mocked enquiries, each carrying its enquiry, as `quotations/` does now
 * that the Quotations screen and the quote form read quotes from their own list.
 */
import type { Enquiry, Quotation } from "../../products/dms/sales/api/types";

export function quotesOf(enquiries: Enquiry[]): Quotation[] {
  return enquiries.flatMap((enquiry) =>
    enquiry.quotes.map((quote) => ({ ...quote, enquiry_id: enquiry.id, enquiry })),
  );
}
