/**
 * Server state for Sales — enquiries, followups, quotes.
 *
 * Uses useOrgQuery / useOrgMutation from @xpredict/api-client.
 * Never imports useQuery or useMutation directly — ESLint refuses it.
 */

import { useOrgMutation, useOrgQuery, useOrgQueryClient } from "@xpredict/api-client";

import {
  addFollowup,
  updateFollowup,
  deleteFollowup,
  createEnquiry,
  deleteQuotation,
  fetchQuotations,
  getQuotationDependencies,
  fetchAmcTypesAt,
  fetchBanks,
  fetchDealerProfile,
  fetchEnquiries,
  fetchProductPresets,
  saveQuotation,
  rejectQuotation,
  reviseQuotation,
  reopenQuotation,
  deleteEnquiry,
  updateEnquiry,
  createBank,
  updateBank,
  deleteBank,
  createProductPreset,
  updateProductPreset,
  deleteProductPreset,
  fetchCommissions,
  fetchCustomers,
  recordCommissionPayment,
} from "../api/enquiries";
import { salesKeys } from "../api/keys";
import type { NewEnquiry, NewFollowup, NewQuotation, BankAccount, NewBankAccount, ProductPreset } from "../api/types";

// ---- Queries ---------------------------------------------------------------

/** `enabled: false` when the person may not see enquiries (a company's tabs). */
export function useEnquiries({ enabled = true }: { enabled?: boolean } = {}) {
  return useOrgQuery({
    key: salesKeys.enquiryList(),
    queryFn: (orgSlug) => fetchEnquiries(orgSlug),
    enabled,
  });
}

/** Every quote the person may see, each with its enquiry in short (2026-12-09). */
export function useQuotations({ enabled = true }: { enabled?: boolean } = {}) {
  return useOrgQuery({
    key: salesKeys.quotations(),
    queryFn: (orgSlug) => fetchQuotations(orgSlug),
    enabled,
  });
}

export function useCustomers(search?: string) {
  return useOrgQuery({
    key: salesKeys.customers(search),
    queryFn: (orgSlug) => fetchCustomers(orgSlug, search),
  });
}

/** R4: `territory` -- the record's territory, so only its own accounts are offered. */
export function useBanks(territory?: string | null) {
  return useOrgQuery({
    key: [...salesKeys.banks(), territory ?? "all"] as const,
    queryFn: (orgSlug) => fetchBanks(orgSlug, territory),
  });
}

/** The AMC types a quote or order filed at `territory` may name; none asked for without one. */
export function useAmcTypesAt(territory: string | undefined) {
  return useOrgQuery({
    key: [...salesKeys.amcTypes(), territory ?? ""] as const,
    queryFn: (orgSlug) => fetchAmcTypesAt(orgSlug, territory!),
    enabled: Boolean(territory),
  });
}

export function useDealerProfile() {
  return useOrgQuery({
    key: salesKeys.dealerProfile(),
    queryFn: (orgSlug) => fetchDealerProfile(orgSlug),
    staleTime: 5 * 60 * 1000,
  });
}

/** R3: `territory` -- the record's territory, so only items that fit it are offered. */
export function useProductPresets(territory?: string | null) {
  return useOrgQuery({
    key: [...salesKeys.products(), territory ?? "all"] as const,
    queryFn: (orgSlug) => fetchProductPresets(orgSlug, territory),
  });
}

// ---- Mutations (one per user action) ---------------------------------------

export function useCreateEnquiry() {
  return useOrgMutation({
    mutationFn: (orgSlug, body: NewEnquiry) => createEnquiry(orgSlug, body),
    // Every "customers" key: a new name makes a customer (the picker, Sales -> Customers).
    invalidates: [salesKeys.enquiries(), [...salesKeys.all(), "customers"]],
  });
}

export function useAddFollowup() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { enquiryId: string; body: NewFollowup },
    ) => addFollowup(orgSlug, variables.enquiryId, variables.body),
    invalidates: [salesKeys.enquiries(), ["site-services"]],
  });
}

export function useUpdateFollowup() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { enquiryId: string; followupId: string; body: Partial<NewFollowup> },
    ) => updateFollowup(orgSlug, variables.enquiryId, variables.followupId, variables.body),
    invalidates: [salesKeys.enquiries(), ["site-services"]],
  });
}

export function useDeleteFollowup() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { enquiryId: string; followupId: string },
    ) => deleteFollowup(orgSlug, variables.enquiryId, variables.followupId),
    invalidates: [salesKeys.enquiries(), ["site-services"]],
  });
}

export function useSaveQuotation() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: {
        enquiryId: string | null;
        body: NewQuotation;
        existingQuoteId?: string;
      },
    ) =>
      saveQuotation(
        orgSlug,
        variables.enquiryId,
        variables.body,
        variables.existingQuoteId,
      ),
    invalidates: [salesKeys.enquiries(), ["site-services"]],
  });
}

export function useRejectQuotation() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { enquiryId: string | null; quoteId: string; reason?: string },
    ) => rejectQuotation(orgSlug, variables.enquiryId, variables.quoteId, variables.reason),
    invalidates: [salesKeys.enquiries()],
  });
}

/**
 * Revise answers with the new draft, which the screen opens in the quote form
 * at once -- and the form finds it in the enquiries list. So the list is
 * refreshed BEFORE the call resolves, or the form would briefly say the quote
 * does not exist.
 */
export function useReviseQuotation() {
  const { invalidate } = useOrgQueryClient();
  return useOrgMutation({
    mutationFn: async (
      orgSlug,
      variables: { enquiryId: string | null; quoteId: string; reason: string },
    ) => {
      const revision = await reviseQuotation(
        orgSlug,
        variables.enquiryId,
        variables.quoteId,
        variables.reason,
      );
      await invalidate(salesKeys.enquiries());
      return revision;
    },
  });
}

export function useReopenQuotation() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { enquiryId: string | null; quoteId: string }) =>
      reopenQuotation(orgSlug, variables.enquiryId, variables.quoteId),
    invalidates: [salesKeys.enquiries()],
  });
}

export function useDeleteQuotation() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { enquiryId: string | null; quoteId: string; confirm?: boolean },
    ) =>
      deleteQuotation(orgSlug, variables.enquiryId, variables.quoteId, variables.confirm),
    invalidates: [salesKeys.enquiries(), ["site-services"]],
  });
}

/** Fetches what a delete would affect, for the confirmation dialog. Reads only. */
export function useQuotationDependencies() {
  return useOrgMutation({
    mutationFn: (orgSlug: string, variables: { enquiryId: string | null; quoteId: string }) =>
      getQuotationDependencies(orgSlug, variables.enquiryId, variables.quoteId),
  });
}

export function useDeleteEnquiry() {
  return useOrgMutation({
    mutationFn: (orgSlug, enquiryId: string) => deleteEnquiry(orgSlug, enquiryId),
    invalidates: [salesKeys.enquiries(), ["site-services"]],
  });
}

export function useUpdateEnquiry() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { enquiryId: string; body: Partial<NewEnquiry> },
    ) => updateEnquiry(orgSlug, variables.enquiryId, variables.body),
    invalidates: [salesKeys.enquiries()],
  });
}

// ---- Master Data Mutations -------------------------------------------------

export function useCreateBank() {
  return useOrgMutation({
    mutationFn: (orgSlug, body: NewBankAccount) => createBank(orgSlug, body),
    invalidates: [salesKeys.banks()],
  });
}

export function useUpdateBank() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { bankId: string; body: Partial<BankAccount> }) =>
      updateBank(orgSlug, variables.bankId, variables.body),
    invalidates: [salesKeys.banks()],
  });
}

export function useDeleteBank() {
  return useOrgMutation({
    mutationFn: (orgSlug, bankId: string) => deleteBank(orgSlug, bankId),
    invalidates: [salesKeys.banks()],
  });
}

export function useCreateProductPreset() {
  return useOrgMutation({
    mutationFn: (orgSlug, body: Partial<ProductPreset> | FormData) =>
      createProductPreset(orgSlug, body),
    invalidates: [salesKeys.products()],
  });
}

export function useUpdateProductPreset() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { productId: string; body: Partial<ProductPreset> | FormData }) =>
      updateProductPreset(orgSlug, variables.productId, variables.body),
    invalidates: [salesKeys.products()],
  });
}

export function useDeleteProductPreset() {
  return useOrgMutation({
    mutationFn: (orgSlug, productId: string) => deleteProductPreset(orgSlug, productId),
    invalidates: [salesKeys.products()],
  });
}

export function useCommissions() {
  return useOrgQuery({
    key: salesKeys.commissions(),
    queryFn: (orgSlug) => fetchCommissions(orgSlug),
  });
}

export function useRecordCommissionPayment() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      payload:
        | FormData
        | {
            type: "COMMISSION" | "LEAD_FEE";
            reference_id: string;
            payment_ref: string;
            amount?: number;
            paid_at?: string;
            notes?: string;
          }
    ) => recordCommissionPayment(orgSlug, payload),
    invalidates: [salesKeys.commissions(), salesKeys.enquiryList()],
  });
}
