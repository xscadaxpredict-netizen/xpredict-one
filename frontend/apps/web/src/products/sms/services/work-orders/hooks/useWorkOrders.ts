/**
 * Server state for Services -> Work Orders. The pickers ask the server again
 * as the person types and keep the last answer on screen. A work order moving
 * moves its request too, so every write refreshes the requests as well.
 */

import { keepPreviousData } from "@tanstack/react-query";
import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { requestKeys } from "../../requests/hooks/useRequests";
import {
  convertRequest,
  createWorkOrder,
  deleteWorkOrder,
  fetchWorkOrderAssetChoices,
  fetchWorkOrderContactChoices,
  fetchWorkOrderCustomerChoices,
  fetchWorkOrderItemChoices,
  fetchWorkOrders,
  setWorkOrderStatus,
  updateWorkOrder,
  type WorkOrderInput,
  type WorkOrderStatus,
} from "../api/workOrders";

export const workOrderKeys = {
  list: () => ["dms", "work-orders", "list"] as const,
  choices: (kind: string, search: string) =>
    ["dms", "work-orders", "choices", kind, search] as const,
};

const AFTER_A_WRITE = [workOrderKeys.list(), requestKeys.list()];

export function useWorkOrders() {
  return useOrgQuery({ key: workOrderKeys.list(), queryFn: (orgSlug) => fetchWorkOrders(orgSlug) });
}

function useChoices<T>(kind: string, search: string, fetch: (org: string, s: string) => Promise<T[]>) {
  return useOrgQuery({
    key: workOrderKeys.choices(kind, search.trim()),
    queryFn: (orgSlug) => fetch(orgSlug, search.trim()),
    placeholderData: keepPreviousData,
  });
}

/** The picked customer's machines only (2026-12-03); off until a customer is picked. */
export function useWorkOrderAssetChoices(search: string, customerId: string | null) {
  return useOrgQuery({
    key: [...workOrderKeys.choices("asset", search.trim()), customerId] as const,
    queryFn: (orgSlug) => fetchWorkOrderAssetChoices(orgSlug, search.trim(), customerId),
    placeholderData: keepPreviousData,
    enabled: customerId !== null,
  });
}
export const useWorkOrderCustomerChoices = (search: string) =>
  useChoices("customer", search, fetchWorkOrderCustomerChoices);
export const useWorkOrderContactChoices = (search: string) =>
  useChoices("contact", search, fetchWorkOrderContactChoices);
/** R3: `territory` -- the work order's, so only items that fit it are offered. */
export function useWorkOrderItemChoices(search: string, territory?: string | null) {
  return useOrgQuery({
    key: [...workOrderKeys.choices("item", search.trim()), territory ?? "all"] as const,
    queryFn: (orgSlug) => fetchWorkOrderItemChoices(orgSlug, search.trim(), territory ?? null),
    placeholderData: keepPreviousData,
  });
}

export function useCreateWorkOrder() {
  return useOrgMutation({
    mutationFn: (orgSlug, input: WorkOrderInput) => createWorkOrder(orgSlug, input),
    invalidates: AFTER_A_WRITE,
  });
}

export function useUpdateWorkOrder() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { workOrderId: string; input: Partial<WorkOrderInput> }) =>
      updateWorkOrder(orgSlug, variables.workOrderId, variables.input),
    invalidates: AFTER_A_WRITE,
  });
}

export function useDeleteWorkOrder() {
  return useOrgMutation({
    mutationFn: (orgSlug, workOrderId: string) => deleteWorkOrder(orgSlug, workOrderId),
    invalidates: AFTER_A_WRITE,
  });
}

export function useSetWorkOrderStatus() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { workOrderId: string; status: WorkOrderStatus; reason?: string },
    ) => setWorkOrderStatus(orgSlug, variables.workOrderId, variables.status, variables.reason),
    invalidates: AFTER_A_WRITE,
  });
}

export function useConvertRequest() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { requestId: string; input: WorkOrderInput }) =>
      convertRequest(orgSlug, variables.requestId, variables.input),
    invalidates: AFTER_A_WRITE,
  });
}
