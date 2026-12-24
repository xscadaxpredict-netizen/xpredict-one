import { request } from "../../../shared/api/request";
import { bodyWithFiles, filesForm } from "../../../shared/components/Attachments";
import type {
  PaymentsBatchPayload,
  PlannerBill,
  AccountsDashboard,
  AgentCommissionRecord,
  CustomerStatement,
  DashboardFilters,
  Bill,
  BillChoices,
  BillWritePayload,
  ApplyCreditInvoicePayload,
  BankAccount,
  CreditNote,
  CreditNoteWritePayload,
  Invoice,
  PaymentMade,
  PaymentMadeWritePayload,
  PaymentReceived,
  RefundCreditNotePayload,
  SalesOrder,
  SalesReturn,
  SalesReturnWritePayload,
} from "./types";

export function fetchAccountsSalesOrders(orgSlug: string): Promise<SalesOrder[]> {
  return request<SalesOrder[]>(`/api/v1/orgs/${orgSlug}/accounts/sales-orders/`);
}

export function fetchAccountsInvoices(orgSlug: string): Promise<Invoice[]> {
  return request<Invoice[]>(`/api/v1/orgs/${orgSlug}/accounts/invoices/`);
}

export function fetchAccountsPayments(orgSlug: string): Promise<PaymentReceived[]> {
  return request<PaymentReceived[]>(`/api/v1/orgs/${orgSlug}/accounts/payments/`);
}

export function fetchAccountsCommissions(orgSlug: string): Promise<AgentCommissionRecord[]> {
  return request<AgentCommissionRecord[]>(`/api/v1/orgs/${orgSlug}/accounts/commissions/`);
}

/**
 * The accounts money may go OUT of: the place you work at's (the owner: the
 * organisation's), and the bill's or credit note's own territory's.
 */
export function fetchPayingBanks(orgSlug: string, territory: string): Promise<BankAccount[]> {
  return request<BankAccount[]>(
    `/api/v1/orgs/${orgSlug}/accounts/banks/?paying=${encodeURIComponent(territory)}`,
  );
}

// ---- Sales Returns ----------------------------------------------------------

export function fetchSalesReturns(orgSlug: string): Promise<SalesReturn[]> {
  return request<SalesReturn[]>(`/api/v1/orgs/${orgSlug}/accounts/sales-returns/`);
}

export function createSalesReturn(
  orgSlug: string,
  payload: SalesReturnWritePayload,
): Promise<SalesReturn> {
  return request<SalesReturn>(`/api/v1/orgs/${orgSlug}/accounts/sales-returns/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateSalesReturn(
  orgSlug: string,
  returnId: string,
  payload: Partial<SalesReturnWritePayload>,
): Promise<SalesReturn> {
  return request<SalesReturn>(`/api/v1/orgs/${orgSlug}/accounts/sales-returns/${returnId}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function receiveSalesReturn(orgSlug: string, returnId: string): Promise<SalesReturn> {
  return request<SalesReturn>(
    `/api/v1/orgs/${orgSlug}/accounts/sales-returns/${returnId}/receive/`,
    { method: "POST", body: JSON.stringify({}) },
  );
}

export function cancelSalesReturn(orgSlug: string, returnId: string): Promise<SalesReturn> {
  return request<SalesReturn>(
    `/api/v1/orgs/${orgSlug}/accounts/sales-returns/${returnId}/cancel/`,
    { method: "POST", body: JSON.stringify({}) },
  );
}

export function deleteSalesReturn(orgSlug: string, returnId: string): Promise<void> {
  return request<void>(`/api/v1/orgs/${orgSlug}/accounts/sales-returns/${returnId}/`, {
    method: "DELETE",
  });
}

// ---- Credit Notes -----------------------------------------------------------

export function fetchCreditNotes(orgSlug: string): Promise<CreditNote[]> {
  return request<CreditNote[]>(`/api/v1/orgs/${orgSlug}/accounts/credit-notes/`);
}

export function createCreditNote(
  orgSlug: string,
  payload: CreditNoteWritePayload,
): Promise<CreditNote> {
  return request<CreditNote>(`/api/v1/orgs/${orgSlug}/accounts/credit-notes/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function applyCreditToInvoice(
  orgSlug: string,
  creditNoteId: string,
  payload: ApplyCreditInvoicePayload,
): Promise<CreditNote> {
  return request<CreditNote>(
    `/api/v1/orgs/${orgSlug}/accounts/credit-notes/${creditNoteId}/apply-invoice/`,
    { method: "POST", body: JSON.stringify(payload) },
  );
}

export function refundCreditNote(
  orgSlug: string,
  creditNoteId: string,
  payload: RefundCreditNotePayload,
): Promise<CreditNote> {
  return request<CreditNote>(
    `/api/v1/orgs/${orgSlug}/accounts/credit-notes/${creditNoteId}/refund/`,
    { method: "POST", body: JSON.stringify(payload) },
  );
}

export function voidCreditNote(
  orgSlug: string,
  creditNoteId: string,
  reason = "",
): Promise<CreditNote> {
  return request<CreditNote>(
    `/api/v1/orgs/${orgSlug}/accounts/credit-notes/${creditNoteId}/void/`,
    { method: "POST", body: JSON.stringify({ reason }) },
  );
}

// ---- Bills ------------------------------------------------------------------

export function fetchBills(orgSlug: string): Promise<Bill[]> {
  return request<Bill[]>(`/api/v1/orgs/${orgSlug}/accounts/bills/`);
}

/** New Bill's start: `poId` for an order's bill; `vendorId` for a picked vendor's details. */
export function fetchBillChoices(
  orgSlug: string,
  poId: string,
  vendorId: string,
): Promise<BillChoices> {
  const qs = poId
    ? `?purchase_order=${encodeURIComponent(poId)}`
    : vendorId
      ? `?vendor=${encodeURIComponent(vendorId)}`
      : "";
  return request<BillChoices>(`/api/v1/orgs/${orgSlug}/accounts/bills/choices/${qs}`);
}

/** View & Confirm: the bill as Create would save it -- nothing is saved. */
export function previewBill(orgSlug: string, payload: BillWritePayload): Promise<Bill> {
  return request<Bill>(`/api/v1/orgs/${orgSlug}/accounts/bills/preview/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createBill(
  orgSlug: string,
  payload: BillWritePayload,
  files?: File[],
): Promise<Bill> {
  return request<Bill>(`/api/v1/orgs/${orgSlug}/accounts/bills/`, {
    method: "POST",
    body: bodyWithFiles(payload, files),
  });
}

/** The vendor's bill, attached to a recorded bill later (2026-12-18). */
export function attachBillFiles(orgSlug: string, billId: string, files: File[]): Promise<Bill> {
  return request<Bill>(`/api/v1/orgs/${orgSlug}/accounts/bills/${billId}/attachments/`, {
    method: "POST",
    body: filesForm(files),
  });
}

export function voidBill(orgSlug: string, billId: string, reason: string): Promise<Bill> {
  return request<Bill>(`/api/v1/orgs/${orgSlug}/accounts/bills/${billId}/void/`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

// ---- Payments Made ----------------------------------------------------------

export function fetchPaymentsMade(orgSlug: string): Promise<PaymentMade[]> {
  return request<PaymentMade[]>(`/api/v1/orgs/${orgSlug}/accounts/payments-made/`);
}

/** The bills a payment can settle: a vendor's open ones, or `billId`'s vendor's. */
export function fetchOpenBills(orgSlug: string, vendorId: string, billId: string): Promise<Bill[]> {
  const qs = billId
    ? `?bill=${encodeURIComponent(billId)}`
    : `?vendor=${encodeURIComponent(vendorId)}`;
  return request<Bill[]>(`/api/v1/orgs/${orgSlug}/accounts/payments-made/open-bills/${qs}`);
}

/**
 * A body as JSON, or -- when proof files go with it -- as a form, list fields
 * as JSON text (the backend reads either).
 */
function withProofs(payload: object & { attachments?: File[] }): BodyInit {
  const { attachments, ...rest } = payload;
  if (!attachments || attachments.length === 0) return JSON.stringify(rest);
  const form = new FormData();
  for (const [key, value] of Object.entries(rest)) {
    if (value === undefined || value === null) continue;
    form.append(
      key,
      typeof value === "string" ? value : JSON.stringify(value),
    );
  }
  for (const file of attachments) form.append("attachments", file);
  return form;
}

function proofForm(files: File[]): FormData {
  const form = new FormData();
  for (const file of files) form.append("attachments", file);
  return form;
}

/** The Payment Planner's bills: everything still owed, soonest due first (2026-12-19). */
export function fetchPaymentPlanner(orgSlug: string): Promise<PlannerBill[]> {
  return request<PlannerBill[]>(`/api/v1/orgs/${orgSlug}/accounts/payables/planner/`);
}

/** Record the planner's chosen payments -- one per vendor, all or nothing. */
export function recordPaymentsBatch(
  orgSlug: string,
  payload: PaymentsBatchPayload,
): Promise<PaymentMade[]> {
  return request<PaymentMade[]>(`/api/v1/orgs/${orgSlug}/accounts/payments-made/batch/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function recordPaymentMade(
  orgSlug: string,
  payload: PaymentMadeWritePayload,
): Promise<PaymentMade> {
  return request<PaymentMade>(`/api/v1/orgs/${orgSlug}/accounts/payments-made/`, {
    method: "POST",
    body: withProofs(payload),
  });
}

export function addPaymentMadeProof(
  orgSlug: string,
  paymentId: string,
  files: File[],
): Promise<PaymentMade> {
  return request<PaymentMade>(
    `/api/v1/orgs/${orgSlug}/accounts/payments-made/${paymentId}/proofs/`,
    { method: "POST", body: proofForm(files) },
  );
}

export function voidPaymentMade(
  orgSlug: string,
  paymentId: string,
  reason: string,
): Promise<PaymentMade> {
  return request<PaymentMade>(
    `/api/v1/orgs/${orgSlug}/accounts/payments-made/${paymentId}/void/`,
    { method: "POST", body: JSON.stringify({ reason }) },
  );
}

function dashboardQuery(filters: Record<string, string | undefined>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value) params.set(key, value);
  }
  const text = params.toString();
  return text ? `?${text}` : "";
}

export function fetchAccountsDashboard(
  orgSlug: string,
  filters: DashboardFilters,
): Promise<AccountsDashboard> {
  return request<AccountsDashboard>(
    `/api/v1/orgs/${orgSlug}/accounts/dashboard/${dashboardQuery({ ...filters })}`,
  );
}

export function fetchCustomerStatement(
  orgSlug: string,
  filters: { customer: string; date_from?: string; date_to?: string },
): Promise<CustomerStatement> {
  return request<CustomerStatement>(
    `/api/v1/orgs/${orgSlug}/accounts/customer-statement/${dashboardQuery(filters)}`,
  );
}
