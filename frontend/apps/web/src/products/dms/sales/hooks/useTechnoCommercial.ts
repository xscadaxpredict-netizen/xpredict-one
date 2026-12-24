/**
 * Server state hooks for Techno-Commercial documents.
 */

import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";
import {
  deleteTechnoCommercialDocument,
  fetchTechnoCommercialChoices,
  fetchTechnoCommercialDocuments,
  updateTechnoCommercialDocument,
  uploadTechnoCommercialDocument,
  type ListTechnoCommercialFilters,
} from "../api/technoCommercial";
import { salesKeys } from "../api/keys";

/** The upload form's customers and quotations; read afresh each time the form opens. */
export function useTechnoCommercialChoices() {
  return useOrgQuery({
    key: salesKeys.technoCommercialChoices(),
    queryFn: (orgSlug) => fetchTechnoCommercialChoices(orgSlug),
    staleTime: 0,
  });
}

export function useTechnoCommercialDocuments(filters?: ListTechnoCommercialFilters) {
  return useOrgQuery({
    key: salesKeys.technoCommercialList(filters),
    queryFn: (orgSlug) => fetchTechnoCommercialDocuments(orgSlug, filters),
  });
}

export function useUploadTechnoCommercialDocument() {
  return useOrgMutation({
    mutationFn: (orgSlug, formData: FormData) =>
      uploadTechnoCommercialDocument(orgSlug, formData),
    invalidates: [salesKeys.technoCommercial()],
  });
}

export function useUpdateTechnoCommercialDocument() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { documentId: string; formData: FormData },
    ) => updateTechnoCommercialDocument(orgSlug, variables.documentId, variables.formData),
    invalidates: [salesKeys.technoCommercial()],
  });
}

export function useDeleteTechnoCommercialDocument() {
  return useOrgMutation({
    mutationFn: (orgSlug, documentId: string) =>
      deleteTechnoCommercialDocument(orgSlug, documentId),
    invalidates: [salesKeys.technoCommercial()],
  });
}

