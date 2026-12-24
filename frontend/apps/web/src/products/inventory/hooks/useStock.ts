/** Server state for Inventory -> Stock (Step 1, 2026-12-22). Any stock change refreshes items too. */

import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { itemKeys } from "../../dms/items/hooks/useItems";
import { inventoryKeys } from "../api/keys";
import {
  createAdjustment,
  createReason,
  deleteAdjustment,
  fetchAdjustment,
  fetchAdjustments,
  fetchItemStock,
  fetchLedger,
  fetchMovements,
  fetchReasons,
  fetchStockOnHand,
  postAdjustment,
  updateAdjustment,
  updateReason,
  voidAdjustment,
  type AdjustmentInput,
  type AdjustmentReason,
  type ReasonDirection,
} from "../api/stock";

/**
 * STOCK IS ALWAYS READ AGAIN when a page opens (2026-12-23): invoices, bills, returns and
 * orders move it from other apps, so a kept copy may be wrong however new it is.
 */
export const FRESH = { staleTime: 0 } as const;

const stockTouched = [inventoryKeys.all(), itemKeys.all()];

export function useStockOnHand() {
  return useOrgQuery({ key: inventoryKeys.stock(), queryFn: (org) => fetchStockOnHand(org), ...FRESH });
}

export function useItemStock(itemId: string) {
  return useOrgQuery({
    key: inventoryKeys.itemStock(itemId),
    queryFn: (org) => fetchItemStock(org, itemId),
    enabled: Boolean(itemId),
    ...FRESH,
  });
}

/** Every item's movements; not asked for once an item is picked. */
export function useMovements(from: string, to: string, enabled: boolean) {
  return useOrgQuery({
    key: inventoryKeys.movements(from, to),
    queryFn: (org) => fetchMovements(org, from, to),
    enabled,
    ...FRESH,
  });
}

export function useLedger(itemId: string, from: string, to: string) {
  return useOrgQuery({
    key: inventoryKeys.ledger(itemId, from, to),
    queryFn: (org) => fetchLedger(org, itemId, from, to),
    enabled: Boolean(itemId),
    ...FRESH,
  });
}

export function useAdjustments() {
  return useOrgQuery({ key: inventoryKeys.adjustments(), queryFn: (org) => fetchAdjustments(org) });
}

export function useAdjustment(id: string) {
  return useOrgQuery({
    key: inventoryKeys.adjustment(id),
    queryFn: (org) => fetchAdjustment(org, id),
    enabled: Boolean(id),
  });
}

export function useSaveAdjustment() {
  return useOrgMutation({
    mutationFn: (org, variables: { id?: string; input: AdjustmentInput }) =>
      variables.id
        ? updateAdjustment(org, variables.id, variables.input)
        : createAdjustment(org, variables.input),
    invalidates: stockTouched,
  });
}

export function usePostAdjustment() {
  return useOrgMutation({
    mutationFn: (org, id: string) => postAdjustment(org, id),
    invalidates: stockTouched,
  });
}

export function useVoidAdjustment() {
  return useOrgMutation({
    mutationFn: (org, variables: { id: string; reason: string }) =>
      voidAdjustment(org, variables.id, variables.reason),
    invalidates: stockTouched,
  });
}

export function useDeleteAdjustment() {
  return useOrgMutation({
    mutationFn: (org, id: string) => deleteAdjustment(org, id),
    invalidates: [inventoryKeys.adjustments()],
  });
}

export function useReasons() {
  return useOrgQuery({ key: inventoryKeys.reasons(), queryFn: (org) => fetchReasons(org) });
}

export function useCreateReason() {
  return useOrgMutation({
    mutationFn: (org, input: { name: string; direction: ReasonDirection }) =>
      createReason(org, input),
    invalidates: [inventoryKeys.reasons()],
  });
}

export function useUpdateReason() {
  return useOrgMutation({
    mutationFn: (
      org,
      variables: {
        id: string;
        input: Partial<Pick<AdjustmentReason, "name" | "direction" | "is_active">>;
      },
    ) => updateReason(org, variables.id, variables.input),
    invalidates: [inventoryKeys.reasons()],
  });
}
