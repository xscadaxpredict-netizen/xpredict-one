/**
 * Invoices (a tax invoice, from a confirmed sales order or standalone,
 * 2026-11-30). No React in this file.
 *
 * NO DRAFT: the review page asks for a PREVIEW -- the whole invoice as Create
 * would save it, nothing saved -- and Create saves it numbered (IN/DLM/2627/0001).
 * An invoice is never edited or deleted; Void keeps its number.
 */

import { request } from "../../../shared/api/request";
import type { Invoice, InvoiceChoices, InvoicePreview } from "../../dms/sales/api/types";

// Accounts' own endpoints (2026-12-17): invoices are Accounts' only.
const base = (orgSlug: string) => `/api/v1/orgs/${orgSlug}/accounts/invoices`;

export async function fetchInvoices(orgSlug: string): Promise<Invoice[]> {
  return request<Invoice[]>(`${base(orgSlug)}/`);
}

export async function fetchInvoice(orgSlug: string, invoiceId: string): Promise<Invoice> {
  return request<Invoice>(`${base(orgSlug)}/${invoiceId}/`);
}

/** The review page: what Create would save, and what is still missing. Saves nothing. */
export async function previewInvoice(
  orgSlug: string,
  choices: InvoiceChoices,
): Promise<InvoicePreview> {
  return request<InvoicePreview>(`${base(orgSlug)}/preview/`, {
    method: "POST",
    body: JSON.stringify(choices),
  });
}

export async function createInvoice(orgSlug: string, choices: InvoiceChoices): Promise<Invoice> {
  return request<Invoice>(`${base(orgSlug)}/`, {
    method: "POST",
    body: JSON.stringify(choices),
  });
}

export async function voidInvoice(
  orgSlug: string,
  invoiceId: string,
  reason: string,
): Promise<Invoice> {
  return request<Invoice>(`${base(orgSlug)}/${invoiceId}/void/`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}
