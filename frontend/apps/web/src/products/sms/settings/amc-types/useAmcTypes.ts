/**
 * Server state for Masters -> AMC Types. A type's name, clauses and documents
 * show on AMC plans and on the plan, quote and sales order forms' type lists, so
 * a write refreshes those too.
 */

import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { salesKeys } from "../../../dms/sales/api/keys";
import { amcPlanKeys } from "../../services/amc-plans/hooks/useAmcPlans";
import {
  createAmcType,
  deleteAmcType,
  deleteAmcTypeDocument,
  fetchAmcTypePlaces,
  fetchAmcTypes,
  updateAmcType,
  uploadAmcTypeDocument,
  type AmcTypeInput,
} from "./amcTypes";

export const amcTypeKeys = {
  list: () => ["sms", "amc-types", "list"] as const,
  places: () => ["sms", "amc-types", "places"] as const,
};

const AFTER_A_WRITE = [
  amcTypeKeys.list(),
  amcPlanKeys.list(),
  amcPlanKeys.choices("type"),
  salesKeys.amcTypes(),
];

export function useAmcTypes() {
  return useOrgQuery({ key: amcTypeKeys.list(), queryFn: (orgSlug) => fetchAmcTypes(orgSlug) });
}

/** Where New AMC Type may file a type (only asked for on New). */
export function useAmcTypePlaces(enabled: boolean) {
  return useOrgQuery({
    key: amcTypeKeys.places(),
    queryFn: (orgSlug) => fetchAmcTypePlaces(orgSlug),
    enabled,
  });
}

export function useCreateAmcType() {
  return useOrgMutation({
    mutationFn: (orgSlug, input: AmcTypeInput) => createAmcType(orgSlug, input),
    invalidates: AFTER_A_WRITE,
  });
}

export function useUpdateAmcType() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { typeId: string; input: Partial<AmcTypeInput> }) =>
      updateAmcType(orgSlug, variables.typeId, variables.input),
    invalidates: AFTER_A_WRITE,
  });
}

export function useDeleteAmcType() {
  return useOrgMutation({
    mutationFn: (orgSlug, typeId: string) => deleteAmcType(orgSlug, typeId),
    invalidates: AFTER_A_WRITE,
  });
}

export function useUploadAmcTypeDocument() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { typeId: string; file: File; title: string }) =>
      uploadAmcTypeDocument(orgSlug, variables.typeId, variables.file, variables.title),
    invalidates: AFTER_A_WRITE,
  });
}

export function useDeleteAmcTypeDocument() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { typeId: string; documentId: string }) =>
      deleteAmcTypeDocument(orgSlug, variables.typeId, variables.documentId),
    invalidates: AFTER_A_WRITE,
  });
}
