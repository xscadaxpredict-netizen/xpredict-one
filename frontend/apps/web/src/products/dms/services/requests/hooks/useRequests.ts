/**
 * Server state for Services -> Requests. Like the asset form's, the pickers
 * ask the server again as the person types and keep the last answer on screen.
 */

import { keepPreviousData } from "@tanstack/react-query";
import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import {
  createRequest,
  deleteRequest,
  fetchRequestAssetChoices,
  fetchRequestCustomerChoices,
  fetchRequestContactChoices,
  fetchRequests,
  setRequestStatus,
  updateRequest,
  type RequestFilters,
  type RequestInput,
  type RequestStatus,
} from "../api/requests";

export const requestKeys = {
  /** Every list, narrowed or not: invalidating it refreshes them all. */
  list: () => ["dms", "requests", "list"] as const,
  narrowed: (filters: RequestFilters) => ["dms", "requests", "list", filters] as const,
  choices: (kind: string, search: string) =>
    ["dms", "requests", "choices", kind, search] as const,
};

export function useRequests() {
  return useOrgQuery({ key: requestKeys.list(), queryFn: (orgSlug) => fetchRequests(orgSlug) });
}

/** One asset's requests (its panel's Requests tab); off while `enabled` is false. */
export function useAssetRequests(assetId: string, enabled: boolean) {
  return useOrgQuery({
    key: requestKeys.narrowed({ asset_id: assetId }),
    queryFn: (orgSlug) => fetchRequests(orgSlug, { asset_id: assetId }),
    enabled,
  });
}

/** The picked customer's machines only (2026-12-03); off until a customer is picked. */
export function useRequestAssetChoices(search: string, customerId: string | null) {
  return useOrgQuery({
    key: [...requestKeys.choices("asset", search.trim()), customerId] as const,
    queryFn: (orgSlug) => fetchRequestAssetChoices(orgSlug, search.trim(), customerId),
    placeholderData: keepPreviousData,
    enabled: customerId !== null,
  });
}

export function useRequestCustomerChoices(search: string) {
  return useOrgQuery({
    key: requestKeys.choices("customer", search.trim()),
    queryFn: (orgSlug) => fetchRequestCustomerChoices(orgSlug, search.trim()),
    placeholderData: keepPreviousData,
  });
}

export function useRequestContactChoices(search: string) {
  return useOrgQuery({
    key: requestKeys.choices("contact", search.trim()),
    queryFn: (orgSlug) => fetchRequestContactChoices(orgSlug, search.trim()),
    placeholderData: keepPreviousData,
  });
}

export function useCreateRequest() {
  return useOrgMutation({
    mutationFn: (orgSlug, input: RequestInput) => createRequest(orgSlug, input),
    invalidates: [requestKeys.list()],
  });
}

export function useUpdateRequest() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { requestId: string; input: Partial<RequestInput> }) =>
      updateRequest(orgSlug, variables.requestId, variables.input),
    invalidates: [requestKeys.list()],
  });
}

export function useDeleteRequest() {
  return useOrgMutation({
    mutationFn: (orgSlug, requestId: string) => deleteRequest(orgSlug, requestId),
    invalidates: [requestKeys.list()],
  });
}

export function useSetRequestStatus() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { requestId: string; status: RequestStatus; reason?: string },
    ) => setRequestStatus(orgSlug, variables.requestId, variables.status, variables.reason),
    invalidates: [requestKeys.list()],
  });
}
