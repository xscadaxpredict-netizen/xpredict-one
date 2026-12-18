import { request } from "../../../shared/api/request";
import type { Invoice, PaymentReceived, RecordPaymentPayload } from "../../dms/sales/api/types";

// Accounts' own endpoints (2026-12-17): payments received are Accounts' only.
const salesBase = (orgSlug: string) => `/api/v1/orgs/${orgSlug}/accounts`;

export async function fetchPayments(orgSlug: string): Promise<PaymentReceived[]> {
  return request<PaymentReceived[]>(`${salesBase(orgSlug)}/payments/`);
}

export async function fetchPayment(orgSlug: string, paymentId: string): Promise<PaymentReceived> {
  return request<PaymentReceived>(`${salesBase(orgSlug)}/payments/${paymentId}/`);
}

export async function fetchOpenInvoices(
  orgSlug: string,
  params?: { companyId?: string; contactId?: string; invoiceId?: string },
): Promise<Invoice[]> {
  const qs = new URLSearchParams();
  if (params?.companyId) qs.set("company_id", params.companyId);
  if (params?.contactId) qs.set("contact_id", params.contactId);
  if (params?.invoiceId) qs.set("invoice_id", params.invoiceId);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return request<Invoice[]>(`${salesBase(orgSlug)}/invoices/open/${suffix}`);
}

export async function recordPayment(
  orgSlug: string,
  payload: RecordPaymentPayload,
): Promise<PaymentReceived> {
  if (payload.attachments && payload.attachments.length > 0) {
    const form = new FormData();
    form.append("amount", String(payload.amount));
    if (payload.payment_date) form.append("payment_date", payload.payment_date);
    form.append("mode", payload.mode);
    if (payload.reference_no) form.append("reference_no", payload.reference_no);
    form.append("deposit_kind", payload.deposit_kind);
    if (payload.bank_account_id) form.append("bank_account_id", payload.bank_account_id);
    if (payload.bank_charges !== undefined) form.append("bank_charges", String(payload.bank_charges));
    if (payload.company_id) form.append("company_id", payload.company_id);
    if (payload.contact_id) form.append("contact_id", payload.contact_id);
    if (payload.notes) form.append("notes", payload.notes);
    form.append("allocations", JSON.stringify(payload.allocations));
    for (const file of payload.attachments) {
      form.append("attachments", file);
    }
    return request<PaymentReceived>(`${salesBase(orgSlug)}/payments/`, {
      method: "POST",
      body: form,
    });
  }

  const { attachments: _attachments, ...jsonPayload } = payload;
  return request<PaymentReceived>(`${salesBase(orgSlug)}/payments/`, {
    method: "POST",
    body: JSON.stringify(jsonPayload),
  });
}

export async function voidPayment(
  orgSlug: string,
  paymentId: string,
  reason: string,
): Promise<PaymentReceived> {
  return request<PaymentReceived>(`${salesBase(orgSlug)}/payments/${paymentId}/void/`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}
