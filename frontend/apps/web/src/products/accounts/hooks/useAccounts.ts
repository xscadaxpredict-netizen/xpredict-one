import { useOrgMutation, useOrgQuery, useOrgQueryClient } from "@xpredict/api-client";

import {
  addPaymentMadeProof,
  applyCreditToInvoice,
  attachBillFiles,
  createBill,
  fetchBillChoices,
  fetchBills,
  fetchOpenBills,
  fetchPaymentsMade,
  fetchPaymentPlanner,
  recordPaymentsBatch,
  previewBill,
  recordPaymentMade,
  voidBill,
  voidPaymentMade,
  cancelSalesReturn,
  createCreditNote,
  createSalesReturn,
  deleteSalesReturn,
  fetchPayingBanks,
  fetchAccountsDashboard,
  fetchCustomerStatement,
  fetchAccountsCommissions,
  fetchAccountsInvoices,
  fetchAccountsPayments,
  fetchAccountsSalesOrders,
  fetchCreditNotes,
  fetchSalesReturns,
  receiveSalesReturn,
  refundCreditNote,
  updateSalesReturn,
  voidCreditNote,
} from "../api/accounts";
import { accountsKeys } from "../api/keys";
import { purchaseKeys } from "../../dms/purchase/api/keys";
import { salesKeys } from "../../dms/sales/api/keys";
import type {
  ApplyCreditInvoicePayload,
  DashboardFilters,
  BillWritePayload,
  CreditNoteWritePayload,
  PaymentMadeWritePayload,
  PaymentsBatchPayload,
  RefundCreditNotePayload,
  SalesReturnWritePayload,
} from "../api/types";

export function useAccountsSalesOrders() {
  return useOrgQuery({
    key: accountsKeys.salesOrders(),
    queryFn: (orgSlug) => fetchAccountsSalesOrders(orgSlug),
  });
}

export function useAccountsInvoices() {
  return useOrgQuery({
    key: accountsKeys.invoices(),
    queryFn: (orgSlug) => fetchAccountsInvoices(orgSlug),
  });
}

export function useAccountsPayments() {
  return useOrgQuery({
    key: accountsKeys.payments(),
    queryFn: (orgSlug) => fetchAccountsPayments(orgSlug),
  });
}

export function useAccountsCommissions() {
  return useOrgQuery({
    key: accountsKeys.commissions(),
    queryFn: (orgSlug) => fetchAccountsCommissions(orgSlug),
  });
}

/** What a payment to a vendor or a refund may go out of; `territory`: the bill's, when known. */
export function usePayingBanks(territory?: string | null) {
  return useOrgQuery({
    key: [...accountsKeys.bankAccounts(), "paying", territory ?? ""] as const,
    queryFn: (orgSlug) => fetchPayingBanks(orgSlug, territory ?? ""),
  });
}

// ---- Sales Returns ----------------------------------------------------------

export function useSalesReturns() {
  return useOrgQuery({
    key: accountsKeys.salesReturns(),
    queryFn: (orgSlug) => fetchSalesReturns(orgSlug),
  });
}

export function useCreateSalesReturn() {
  const qc = useOrgQueryClient();
  return useOrgMutation({
    mutationFn: (orgSlug, payload: SalesReturnWritePayload) => createSalesReturn(orgSlug, payload),
    onSuccess: () => refreshReturnsAndCredits(qc),
  });
}

export function useUpdateSalesReturn() {
  const qc = useOrgQueryClient();
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      { returnId, payload }: { returnId: string; payload: Partial<SalesReturnWritePayload> },
    ) => updateSalesReturn(orgSlug, returnId, payload),
    onSuccess: () => refreshReturnsAndCredits(qc),
  });
}

export function useReceiveSalesReturn() {
  const qc = useOrgQueryClient();
  return useOrgMutation({
    mutationFn: (orgSlug, returnId: string) => receiveSalesReturn(orgSlug, returnId),
    onSuccess: () => refreshReturnsAndCredits(qc),
  });
}

export function useCancelSalesReturn() {
  const qc = useOrgQueryClient();
  return useOrgMutation({
    mutationFn: (orgSlug, returnId: string) => cancelSalesReturn(orgSlug, returnId),
    onSuccess: () => refreshReturnsAndCredits(qc),
  });
}

export function useDeleteSalesReturn() {
  const qc = useOrgQueryClient();
  return useOrgMutation({
    mutationFn: (orgSlug, returnId: string) => deleteSalesReturn(orgSlug, returnId),
    onSuccess: () => refreshReturnsAndCredits(qc),
  });
}

// ---- Credit Notes -----------------------------------------------------------

export function useCreditNotes() {
  return useOrgQuery({
    key: accountsKeys.creditNotes(),
    queryFn: (orgSlug) => fetchCreditNotes(orgSlug),
  });
}

export function useCreateCreditNote() {
  const qc = useOrgQueryClient();
  return useOrgMutation({
    mutationFn: (orgSlug, payload: CreditNoteWritePayload) => createCreditNote(orgSlug, payload),
    onSuccess: () => refreshReturnsAndCredits(qc),
  });
}

export function useApplyCreditToInvoice() {
  const qc = useOrgQueryClient();
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      { creditNoteId, payload }: { creditNoteId: string; payload: ApplyCreditInvoicePayload },
    ) => applyCreditToInvoice(orgSlug, creditNoteId, payload),
    onSuccess: () => refreshReturnsAndCredits(qc),
  });
}

export function useRefundCreditNote() {
  const qc = useOrgQueryClient();
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      { creditNoteId, payload }: { creditNoteId: string; payload: RefundCreditNotePayload },
    ) => refundCreditNote(orgSlug, creditNoteId, payload),
    onSuccess: () => refreshReturnsAndCredits(qc),
  });
}

export function useVoidCreditNote() {
  const qc = useOrgQueryClient();
  return useOrgMutation({
    mutationFn: (orgSlug, { creditNoteId, reason }: { creditNoteId: string; reason?: string }) =>
      voidCreditNote(orgSlug, creditNoteId, reason),
    onSuccess: () => refreshReturnsAndCredits(qc),
  });
}

// ---- Bills ------------------------------------------------------------------

export function useBills() {
  return useOrgQuery({
    key: accountsKeys.bills(),
    queryFn: (orgSlug) => fetchBills(orgSlug),
  });
}

export function useBillChoices(poId: string, vendorId: string) {
  return useOrgQuery({
    key: accountsKeys.billChoices(poId, vendorId),
    queryFn: (orgSlug) => fetchBillChoices(orgSlug, poId, vendorId),
  });
}

export function usePreviewBill() {
  return useOrgMutation({
    mutationFn: (orgSlug, payload: BillWritePayload) => previewBill(orgSlug, payload),
  });
}

/** A bill made from an order changes that order's row (its bill), so both refresh. */
export function useCreateBill() {
  return useOrgMutation({
    mutationFn: (orgSlug, payload: BillWritePayload & { files?: File[] }) => {
      const { files, ...body } = payload;
      return createBill(orgSlug, body, files);
    },
    invalidates: [accountsKeys.bills(), purchaseKeys.orders()],
  });
}

export function useAttachBillFiles() {
  return useOrgMutation({
    mutationFn: (orgSlug, { billId, files }: { billId: string; files: File[] }) =>
      attachBillFiles(orgSlug, billId, files),
    invalidates: [accountsKeys.bills()],
  });
}

export function useVoidBill() {
  return useOrgMutation({
    mutationFn: (orgSlug, { billId, reason }: { billId: string; reason: string }) =>
      voidBill(orgSlug, billId, reason),
    invalidates: [accountsKeys.bills(), purchaseKeys.orders()],
  });
}

// ---- Payments Made ----------------------------------------------------------

export function usePaymentsMade() {
  return useOrgQuery({
    key: accountsKeys.paymentsMade(),
    queryFn: (orgSlug) => fetchPaymentsMade(orgSlug),
  });
}

/** Asked only once a vendor is picked, or a bill named (Record payment on a bill). */
export function useOpenBills(vendorId: string, billId: string) {
  return useOrgQuery({
    key: accountsKeys.openBills(vendorId, billId),
    queryFn: (orgSlug) => fetchOpenBills(orgSlug, vendorId, billId),
    enabled: Boolean(vendorId || billId),
  });
}

/** A payment changes its bills' paid / balance / status, so bills refresh too. */
export function usePaymentPlanner() {
  return useOrgQuery({
    key: accountsKeys.planner(),
    queryFn: (orgSlug) => fetchPaymentPlanner(orgSlug),
  });
}

export function useRecordPaymentsBatch() {
  return useOrgMutation({
    mutationFn: (orgSlug, payload: PaymentsBatchPayload) => recordPaymentsBatch(orgSlug, payload),
    invalidates: [accountsKeys.all(), purchaseKeys.orders()],
  });
}

export function useRecordPaymentMade() {
  return useOrgMutation({
    mutationFn: (orgSlug, payload: PaymentMadeWritePayload) => recordPaymentMade(orgSlug, payload),
    // Everything in Accounts (payments, bills, open bills) and Accounts' PO rows.
    invalidates: [accountsKeys.all(), purchaseKeys.orders()],
  });
}

export function useVoidPaymentMade() {
  return useOrgMutation({
    mutationFn: (orgSlug, { paymentId, reason }: { paymentId: string; reason: string }) =>
      voidPaymentMade(orgSlug, paymentId, reason),
    // Everything in Accounts (payments, bills, open bills) and Accounts' PO rows.
    invalidates: [accountsKeys.all(), purchaseKeys.orders()],
  });
}

export function useAddPaymentMadeProof() {
  return useOrgMutation({
    mutationFn: (orgSlug, { paymentId, files }: { paymentId: string; files: File[] }) =>
      addPaymentMadeProof(orgSlug, paymentId, files),
    invalidates: [accountsKeys.paymentsMade()],
  });
}

/**
 * A return or credit note moves the invoice too (its Returned tag, its paid /
 * balance / status) and its sales order: refresh all of Accounts and Sales.
 */
function refreshReturnsAndCredits(qc: ReturnType<typeof useOrgQueryClient>) {
  void qc.invalidate(accountsKeys.all());
  void qc.invalidate(salesKeys.all());
}

export function useAccountsDashboard(filters: DashboardFilters) {
  return useOrgQuery({
    key: accountsKeys.dashboard(
      filters.date_from ?? "",
      filters.date_to ?? "",
      filters.customer ?? "",
      filters.vendor ?? "",
    ),
    queryFn: (orgSlug) => fetchAccountsDashboard(orgSlug, filters),
  });
}

export function useCustomerStatement(customer: string, from?: string, to?: string) {
  return useOrgQuery({
    key: accountsKeys.statement(customer, from ?? "", to ?? ""),
    queryFn: (orgSlug) =>
      fetchCustomerStatement(orgSlug, { customer, date_from: from, date_to: to }),
    enabled: Boolean(customer),
  });
}
