import { request } from "../../../../shared/api/request";
import type { QuotationStatus } from "./types";

export interface TechnoCommercialDocument {
  owner?: { id: string; name: string } | null;
  territory_id?: string;
  id: string;
  title: string;
  file_url: string;
  file_name: string;
  file_size: string;
  mime_type: string;
  notes: string;
  /** Who it is for (2026-12-24): a customer, maybe one of its quotations; neither: general. */
  customer?: string | null;
  /** The customer's name -- or one typed, on a document from before it had a customer. */
  customer_name?: string;
  /** Only on older documents: the confirmed site it was filed against. */
  site?: string | null;
  site_name?: string;
  quotation?: string | null;
  quote_number?: string;
  created_by_user_id: string | null;
  updated_by_user_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface ListTechnoCommercialFilters {
  search?: string;
}

export async function fetchTechnoCommercialDocuments(
  orgSlug: string,
  filters?: ListTechnoCommercialFilters,
): Promise<TechnoCommercialDocument[]> {
  const params = new URLSearchParams();
  if (filters?.search) {
    params.set("search", filters.search);
  }

  const queryString = params.toString() ? `?${params.toString()}` : "";
  return request<TechnoCommercialDocument[]>(
    `/api/v1/orgs/${orgSlug}/dms/sales/techno-commercial/${queryString}`,
  );
}

export async function uploadTechnoCommercialDocument(
  orgSlug: string,
  formData: FormData,
): Promise<TechnoCommercialDocument> {
  return request<TechnoCommercialDocument>(
    `/api/v1/orgs/${orgSlug}/dms/sales/techno-commercial/`,
    {
      method: "POST",
      body: formData,
    },
  );
}

export async function updateTechnoCommercialDocument(
  orgSlug: string,
  documentId: string,
  formData: FormData,
): Promise<TechnoCommercialDocument> {
  return request<TechnoCommercialDocument>(
    `/api/v1/orgs/${orgSlug}/dms/sales/techno-commercial/${documentId}/`,
    {
      method: "PATCH",
      body: formData,
    },
  );
}

export async function deleteTechnoCommercialDocument(
  orgSlug: string,
  documentId: string,
): Promise<void> {
  return request<void>(
    `/api/v1/orgs/${orgSlug}/dms/sales/techno-commercial/${documentId}/`,
    {
      method: "DELETE",
    },
  );
}

/** The customers and quotations a document can be uploaded to, as the person may see them. */
export interface TechnoCommercialChoices {
  customers: { id: string; name: string; detail: string }[];
  /** Newest first; a revised quotation as its latest version only. */
  quotations: TechnoCommercialQuotation[];
}

export interface TechnoCommercialQuotation {
  id: string;
  quote_no: string;
  title: string;
  status: QuotationStatus;
  created_at: string;
  customer_id: string;
  customer_name: string;
}

export function fetchTechnoCommercialChoices(orgSlug: string): Promise<TechnoCommercialChoices> {
  return request<TechnoCommercialChoices>(
    `/api/v1/orgs/${orgSlug}/dms/sales/techno-commercial/choices/`,
  );
}
