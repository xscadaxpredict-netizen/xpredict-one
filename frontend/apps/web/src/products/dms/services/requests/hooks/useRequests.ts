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
  fetchRequestCompanyChoices,
  fetchRequestContactChoices,
  fetchRequests,
  setRequestStatus,
  updateRequest,
  type RequestInput,
  type RequestStatus,
} from "../api/requests";

export const requestKeys = {
  list: () => ["dms", "requests", "list"] as const,
  choices: (kind: string, search: string) =>
    ["dms", "requests", "choices", kind, search] as const,
};

export function useRequests() {
  return useOrgQuery({ key: requestKeys.list(), queryFn: (orgSlug) => fetchRequests(orgSlug) });
}

export function useRequestAssetChoices(search: string) {
  return useOrgQuery({
    key: requestKeys.choices("asset", search.trim()),
    queryFn: (orgSlug) => fetchRequestAssetChoices(orgSlug, search.trim()),
    placeholderData: keepPreviousData,
  });
}

export function useRequestCompanyChoices(search: string) {
  return useOrgQuery({
    key: requestKeys.choices("company", search.trim()),
    queryFn: (orgSlug) => fetchRequestCompanyChoices(orgSlug, search.trim()),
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
