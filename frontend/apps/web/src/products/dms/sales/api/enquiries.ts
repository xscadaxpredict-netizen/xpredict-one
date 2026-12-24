/**
 * Sales API functions. No React in this file.
 */

// Removed local ApiError import as it is in request.ts

import type {
  BankAccount,
  NewBankAccount,
  Customer,
  Enquiry,
  NewEnquiry,
  NewFollowup,
  NewQuotation,
  ProductPreset,
  Quotation,
  QuotationDependencies,
} from "./types";

import { request } from "../../../../shared/api/request";
import {
  isAccountsRoute,
  isInventoryRoute,
  isProcurementRoute,
  isSmsRoute,
} from "../../../../shared/appContext";


// ---- API functions ---------------------------------------------------------

export async function fetchEnquiries(
  orgSlug: string,
): Promise<Enquiry[]> {
  return request<Enquiry[]>(`/api/v1/orgs/${orgSlug}/dms/sales/enquiries/`);
}

export async function createEnquiry(
  orgSlug: string,
  body: NewEnquiry,
): Promise<Enquiry> {
  return request<Enquiry>(`/api/v1/orgs/${orgSlug}/dms/sales/enquiries/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function addFollowup(
  orgSlug: string,
  enquiryId: string,
  body: NewFollowup,
): Promise<Enquiry> {
  return request<Enquiry>(`/api/v1/orgs/${orgSlug}/dms/sales/enquiries/${enquiryId}/followups/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function updateFollowup(
  orgSlug: string,
  enquiryId: string,
  followupId: string,
  body: Partial<NewFollowup>,
): Promise<Enquiry> {
  return request<Enquiry>(`/api/v1/orgs/${orgSlug}/dms/sales/enquiries/${enquiryId}/followups/${followupId}/`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export async function deleteFollowup(
  orgSlug: string,
  enquiryId: string,
  followupId: string,
): Promise<Enquiry> {
  return request<Enquiry>(`/api/v1/orgs/${orgSlug}/dms/sales/enquiries/${enquiryId}/followups/${followupId}/`, {
    method: "DELETE",
  });
}

/**
 * Where a quote's endpoints are: under its enquiry when it was made from one,
 * or `quotations/` for a quote with NO enquiry (the owner, 2026-12-02).
 */
function quotesUrl(orgSlug: string, enquiryId: string | null): string {
  return enquiryId
    ? `/api/v1/orgs/${orgSlug}/dms/sales/enquiries/${enquiryId}/quotations/`
    : `/api/v1/orgs/${orgSlug}/dms/sales/quotations/`;
}

/**
 * Sales -> Quotations: EVERY quote the person may see, with or without an
 * enquiry (2026-12-09) -- a quote's own owner sees it even when they cannot
 * see the enquiry it came from. Each carries its enquiry in short.
 */
export async function fetchQuotations(orgSlug: string): Promise<Quotation[]> {
  return request<Quotation[]>(quotesUrl(orgSlug, null));
}

/**
 * Save a quote. Answers with the enquiry (a quote made from one) or the quote
 * itself (one with no enquiry).
 */
export async function saveQuotation(
  orgSlug: string,
  enquiryId: string | null,
  body: NewQuotation,
  existingQuoteId?: string,
): Promise<Enquiry | Quotation> {
  const url = existingQuoteId
    ? `${quotesUrl(orgSlug, enquiryId)}?quote_id=${existingQuoteId}`
    : quotesUrl(orgSlug, enquiryId);
  return request<Enquiry | Quotation>(url, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** The customer turned a sent quote down; the reason is kept in its history. */
export async function rejectQuotation(
  orgSlug: string,
  enquiryId: string | null,
  quoteId: string,
  reason = "",
): Promise<Enquiry | Quotation> {
  return request<Enquiry | Quotation>(`${quotesUrl(orgSlug, enquiryId)}${quoteId}/reject/`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

/**
 * REVISE a sent or rejected quote (2026-11-30): a new draft version, numbered
 * "-R1", "-R2"; the old one is kept as Revised. Answers with the new draft.
 */
export async function reviseQuotation(
  orgSlug: string,
  enquiryId: string | null,
  quoteId: string,
  reason: string,
): Promise<Quotation> {
  return request<Quotation>(`${quotesUrl(orgSlug, enquiryId)}${quoteId}/revise/`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

/** Mark a rejected quote as sent again. */
export async function reopenQuotation(
  orgSlug: string,
  enquiryId: string | null,
  quoteId: string,
): Promise<Enquiry | Quotation> {
  return request<Enquiry | Quotation>(`${quotesUrl(orgSlug, enquiryId)}${quoteId}/reopen/`, {
    method: "POST",
  });
}

/**
 * `confirm` says the user has seen `getQuotationDependencies` and agreed. The
 * backend refuses (409) to delete a quote with dependents without it.
 */
export async function deleteQuotation(
  orgSlug: string,
  enquiryId: string | null,
  quoteId: string,
  confirm = false,
): Promise<Enquiry | void> {
  const query = confirm ? "?confirm=true" : "";
  return request<Enquiry | void>(`${quotesUrl(orgSlug, enquiryId)}${quoteId}/${query}`, {
    method: "DELETE",
  });
}

export async function getQuotationDependencies(
  orgSlug: string,
  enquiryId: string | null,
  quoteId: string,
): Promise<QuotationDependencies> {
  return request<QuotationDependencies>(`${quotesUrl(orgSlug, enquiryId)}${quoteId}/dependencies/`);
}

export async function deleteEnquiry(orgSlug: string, enquiryId: string): Promise<void> {
  return request<void>(`/api/v1/orgs/${orgSlug}/dms/sales/enquiries/${enquiryId}/`, {
    method: "DELETE",
  });
}

export async function updateEnquiry(
  orgSlug: string,
  enquiryId: string,
  body: Partial<NewEnquiry>,
): Promise<Enquiry> {
  return request<Enquiry>(`/api/v1/orgs/${orgSlug}/dms/sales/enquiries/${enquiryId}/`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

/** Item presets, AMC types and your company's details for a form: Accounts' own inside Accounts (2026-12-17). */
const formHelpersBase = (orgSlug: string) => {
  if (isAccountsRoute()) return `/api/v1/orgs/${orgSlug}/accounts`;
  if (isProcurementRoute()) return `/api/v1/orgs/${orgSlug}/procurement`;
  return `/api/v1/orgs/${orgSlug}/dms/sales`;
};

/** The customer picker's search: each app's own customers list (2026-12-17). */
const customersBase = (orgSlug: string) => {
  if (isSmsRoute()) return `/api/v1/orgs/${orgSlug}/sms/customers`;
  if (isAccountsRoute()) return `/api/v1/orgs/${orgSlug}/accounts/customers`;
  if (isInventoryRoute()) return `/api/v1/orgs/${orgSlug}/inventory/customers`;
  return `/api/v1/orgs/${orgSlug}/dms/sales/customers`;
};

/** Bank accounts: each app's own views (2026-12-17) -- Accounts' or DMS's. */
const banksBase = (orgSlug: string) =>
  isAccountsRoute() ? `/api/v1/orgs/${orgSlug}/accounts/banks` : `/api/v1/orgs/${orgSlug}/dms/sales/banks`;

/** What a form asks when its record's territory decides the list (R3, R4). */
const atTerritory = (territory?: string | null) =>
  territory ? `?territory=${encodeURIComponent(territory)}` : "";

/**
 * Bank accounts. `territory` (R4): that of the record being written -- only its
 * own accounts; left out, every account the person may see.
 */
export async function fetchBanks(
  orgSlug: string,
  territory?: string | null,
): Promise<BankAccount[]> {
  return request<BankAccount[]>(`${banksBase(orgSlug)}/${atTerritory(territory)}`);
}

/**
 * The AMC types an AMC quote or sales order filed at `territory` may name: its
 * own active ones and the organisation's shared ones (2026-12-19).
 */
export async function fetchAmcTypesAt(
  orgSlug: string,
  territory: string,
): Promise<{ id: string; name: string }[]> {
  return request<{ id: string; name: string }[]>(
    `${formHelpersBase(orgSlug)}/amc-types/${atTerritory(territory)}`,
  );
}

/**
 * The item picker. `territory` (R3): the territory of the record being edited --
 * only the items that fit it; left out, every item the person may see.
 */
export async function fetchProductPresets(
  orgSlug: string,
  territory?: string | null,
): Promise<ProductPreset[]> {
  return request<ProductPreset[]>(`${formHelpersBase(orgSlug)}/products/${atTerritory(territory)}`);
}


// ---- Master Data (Bank Accounts & Products) --------------------------------

export async function createBank(
  orgSlug: string,
  body: NewBankAccount,
): Promise<BankAccount> {
  return request<BankAccount>(`${banksBase(orgSlug)}/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function updateBank(
  orgSlug: string,
  bankId: string,
  body: Partial<BankAccount>,
): Promise<BankAccount> {
  return request<BankAccount>(`${banksBase(orgSlug)}/${bankId}/`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export async function deleteBank(
  orgSlug: string,
  bankId: string,
): Promise<void> {
  return request<void>(`${banksBase(orgSlug)}/${bankId}/`, {
    method: "DELETE",
  });
}

export async function createProductPreset(
  orgSlug: string,
  body: Partial<ProductPreset> | FormData,
): Promise<ProductPreset> {
  const isFormData = body instanceof FormData;
  return request<ProductPreset>(`/api/v1/orgs/${orgSlug}/dms/sales/products/`, {
    method: "POST",
    body: isFormData ? body : JSON.stringify(body),
  });
}

export async function updateProductPreset(
  orgSlug: string,
  productId: string,
  body: Partial<ProductPreset> | FormData,
): Promise<ProductPreset> {
  const isFormData = body instanceof FormData;
  return request<ProductPreset>(`/api/v1/orgs/${orgSlug}/dms/sales/products/${productId}/`, {
    method: "PATCH",
    body: isFormData ? body : JSON.stringify(body),
  });
}

export async function deleteProductPreset(
  orgSlug: string,
  productId: string,
): Promise<void> {
  return request<void>(`/api/v1/orgs/${orgSlug}/dms/sales/products/${productId}/`, {
    method: "DELETE",
  });
}

export interface DealerProfile {
  id: string | null;
  company_name: string;
  address: string;
  city: string;
  state: string;
  postal_code: string;
  contact_person: string;
  email: string;
  phone: string;
  gstin: string;
  pan: string;
  is_dealer: boolean;
}

export async function fetchDealerProfile(orgSlug: string): Promise<DealerProfile> {
  return request<DealerProfile>(`${formHelpersBase(orgSlug)}/dealer-profile/`);
}

export async function fetchCustomers(orgSlug: string, search?: string): Promise<Customer[]> {
  const url = search
    ? `${customersBase(orgSlug)}/?search=${encodeURIComponent(search)}`
    : `${customersBase(orgSlug)}/`;
  return request<Customer[]>(url);
}
