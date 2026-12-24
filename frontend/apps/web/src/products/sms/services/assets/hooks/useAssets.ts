/**
 * Server state for Services -> Assets. The pickers ask the server again as the
 * person types (it sends at most 50 matches) and keep the last answer on screen
 * while the next one loads, so the list does not flicker empty between keys.
 */

import { keepPreviousData } from "@tanstack/react-query";
import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import {
  createAsset,
  deleteAsset,
  fetchAssets,
  fetchCustomerChoices,
  fetchContactChoices,
  fetchItemChoices,
  updateAsset,
  type AssetInput,
} from "../api/assets";

export const assetKeys = {
  all: () => ["dms", "assets"] as const,
  list: () => ["dms", "assets", "list"] as const,
  choices: (kind: string, search: string) => ["dms", "assets", "choices", kind, search] as const,
};

export function useAssets() {
  return useOrgQuery({ key: assetKeys.list(), queryFn: (orgSlug) => fetchAssets(orgSlug) });
}

export function useItemChoices(search: string, territory?: string | null) {
  return useOrgQuery({
    key: [...assetKeys.choices("item", search.trim()), territory ?? "all"] as const,
    queryFn: (orgSlug) => fetchItemChoices(orgSlug, search.trim(), territory),
    placeholderData: keepPreviousData,
  });
}

export function useCustomerChoices(search: string) {
  return useOrgQuery({
    key: assetKeys.choices("customer", search.trim()),
    queryFn: (orgSlug) => fetchCustomerChoices(orgSlug, search.trim()),
    placeholderData: keepPreviousData,
  });
}

export function useContactChoices(search: string) {
  return useOrgQuery({
    key: assetKeys.choices("contact", search.trim()),
    queryFn: (orgSlug) => fetchContactChoices(orgSlug, search.trim()),
    placeholderData: keepPreviousData,
  });
}

export function useCreateAsset() {
  return useOrgMutation({
    mutationFn: (orgSlug, input: AssetInput) => createAsset(orgSlug, input),
    invalidates: [assetKeys.list()],
  });
}

export function useUpdateAsset() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { assetId: string; input: Partial<AssetInput> }) =>
      updateAsset(orgSlug, variables.assetId, variables.input),
    invalidates: [assetKeys.list()],
  });
}

export function useDeleteAsset() {
  return useOrgMutation({
    mutationFn: (orgSlug, assetId: string) => deleteAsset(orgSlug, assetId),
    invalidates: [assetKeys.list()],
  });
}
