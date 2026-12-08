/**
 * Server state for Services -> AMC Plans. A plan changes what an ASSET says
 * about its AMC, so every write refreshes the assets too.
 */

import { keepPreviousData } from "@tanstack/react-query";
import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { assetKeys } from "../../assets/hooks/useAssets";
import {
  createAmcPlan,
  deleteAmcPlan,
  fetchAmcAssetChoices,
  fetchAmcCustomerChoices,
  fetchAmcTypeChoices,
  fetchAmcPlans,
  setAmcPlanStatus,
  updateAmcPlan,
  type AmcPlanInput,
  type AmcPlanStatus,
} from "../api/amcPlans";

export const amcPlanKeys = {
  list: () => ["dms", "amc-plans", "list"] as const,
  choices: (kind: string, ...more: (string | null)[]) =>
    ["dms", "amc-plans", "choices", kind, ...more] as const,
};

const AFTER_A_WRITE = [amcPlanKeys.list(), assetKeys.all()];

export function useAmcPlans() {
  return useOrgQuery({ key: amcPlanKeys.list(), queryFn: (orgSlug) => fetchAmcPlans(orgSlug) });
}

export function useAmcCustomerChoices(search: string) {
  return useOrgQuery({
    key: amcPlanKeys.choices("customer", search.trim()),
    queryFn: (orgSlug) => fetchAmcCustomerChoices(orgSlug, search.trim()),
    placeholderData: keepPreviousData,
  });
}

/** The picked customer's assets; off until a customer is picked. */
export function useAmcAssetChoices(customerId: string | null) {
  return useOrgQuery({
    key: amcPlanKeys.choices("asset", customerId),
    queryFn: (orgSlug) => fetchAmcAssetChoices(orgSlug, customerId ?? ""),
    enabled: customerId !== null,
  });
}

/** The active AMC types for the form's picker, with their clauses. */
export function useAmcTypeChoices() {
  return useOrgQuery({
    key: amcPlanKeys.choices("type"),
    queryFn: (orgSlug) => fetchAmcTypeChoices(orgSlug),
  });
}

export function useCreateAmcPlan() {
  return useOrgMutation({
    mutationFn: (orgSlug, input: AmcPlanInput) => createAmcPlan(orgSlug, input),
    invalidates: AFTER_A_WRITE,
  });
}

export function useUpdateAmcPlan() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { planId: string; input: Partial<AmcPlanInput> }) =>
      updateAmcPlan(orgSlug, variables.planId, variables.input),
    invalidates: AFTER_A_WRITE,
  });
}

export function useDeleteAmcPlan() {
  return useOrgMutation({
    mutationFn: (orgSlug, planId: string) => deleteAmcPlan(orgSlug, planId),
    invalidates: AFTER_A_WRITE,
  });
}

export function useSetAmcPlanStatus() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { planId: string; status: AmcPlanStatus; reason?: string }) =>
      setAmcPlanStatus(orgSlug, variables.planId, variables.status, variables.reason),
    invalidates: AFTER_A_WRITE,
  });
}
