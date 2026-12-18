/**
 * Server state for sales orders (2026-11-28). Every write refreshes the
 * enquiries too: an order moves its quote's and its enquiry's status.
 */

import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { salesKeys } from "../api/keys";
import {
  confirmSalesOrder,
  convertToSalesOrder,
  createSalesOrder,
  deleteSalesOrder,
  fetchSalesOrder,
  fetchSalesOrders,
  fetchSiteChoices,
  updateSalesOrder,
  voidSalesOrder,
} from "../api/salesOrders";
import type { NewSalesOrder, SalesOrderUpdate } from "../api/types";

const AFTER_A_WRITE = [salesKeys.salesOrders(), salesKeys.enquiries(), salesKeys.confirmedSites()] as const;

/** `enabled: false` when the person may not see sales orders (a company's tabs). */
export function useSalesOrders({ enabled = true }: { enabled?: boolean } = {}) {
  return useOrgQuery({
    key: salesKeys.salesOrders(),
    queryFn: (orgSlug) => fetchSalesOrders(orgSlug),
    enabled,
  });
}

export function useSalesOrder(orderId: string | undefined) {
  return useOrgQuery({
    key: salesKeys.salesOrder(orderId ?? ""),
    queryFn: (orgSlug) => fetchSalesOrder(orgSlug, orderId ?? ""),
    enabled: Boolean(orderId),
  });
}

export function useSiteChoices(orderId: string | undefined, enabled: boolean) {
  return useOrgQuery({
    key: salesKeys.siteChoices(orderId ?? ""),
    queryFn: (orgSlug) => fetchSiteChoices(orgSlug, orderId ?? ""),
    enabled: Boolean(orderId) && enabled,
  });
}

export function useConvertToSalesOrder() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { enquiryId: string | null; quoteId: string }) =>
      convertToSalesOrder(orgSlug, variables.enquiryId, variables.quoteId),
    invalidates: AFTER_A_WRITE,
  });
}

/** New Sales Order: a DIRECT order (2026-12-02). */
export function useCreateSalesOrder() {
  return useOrgMutation({
    mutationFn: (orgSlug, body: NewSalesOrder) => createSalesOrder(orgSlug, body),
    invalidates: AFTER_A_WRITE,
  });
}

export function useUpdateSalesOrder() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { orderId: string; body: SalesOrderUpdate }) =>
      updateSalesOrder(orgSlug, variables.orderId, variables.body),
    invalidates: AFTER_A_WRITE,
  });
}

export function useDeleteSalesOrder() {
  return useOrgMutation({
    mutationFn: (orgSlug, orderId: string) => deleteSalesOrder(orgSlug, orderId),
    invalidates: AFTER_A_WRITE,
  });
}

export function useConfirmSalesOrder() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { orderId: string; siteId?: string | null }) =>
      confirmSalesOrder(orgSlug, variables.orderId, variables.siteId ?? null),
    invalidates: AFTER_A_WRITE,
  });
}

export function useVoidSalesOrder() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { orderId: string; reason: string; confirm?: boolean },
    ) => voidSalesOrder(orgSlug, variables.orderId, variables.reason, variables.confirm),
    invalidates: AFTER_A_WRITE,
  });
}
