/**
 * Server state for DMS -> Items. A change refreshes the list AND the quote
 * form's item picker (`salesKeys.products()`), which reads the same items.
 */

import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { ecommerceKeys } from "../../../ecommerce/api/keys";
import { salesKeys } from "../../sales/api/keys";
import {
  createItem,
  fetchItems,
  itemsApp,
  setItemActive,
  updateItem,
  type ItemInput,
} from "../api/items";

/**
 * ONE CACHE PER APP (2026-12-22): DMS, Accounts, SMS, E-commerce and Inventory read
 * items from their own endpoints, and Inventory's carry stock. Under one shared key,
 * opening Inventory after DMS first showed DMS's copy -- no stock value, the opening
 * stock as "on hand" -- until a refresh. `all()` is the prefix every change refreshes.
 */
export const itemKeys = {
  all: () => ["items"] as const,
  list: () => ["items", itemsApp()] as const,
};

// ["inventory", "stock"]: an item saved in Inventory may start tracking (opening stock).
const touched = [
  itemKeys.all(),
  salesKeys.products(),
  ecommerceKeys.catalog(),
  ["inventory", "stock"] as const,
];

export function useItems() {
  return useOrgQuery({
    key: itemKeys.list(),
    queryFn: (orgSlug) => fetchItems(orgSlug),
    // Inventory's list carries stock, which other apps move: read it again each time.
    ...(itemsApp() === "inventory" ? { staleTime: 0 } : {}),
  });
}

export function useCreateItem() {
  return useOrgMutation({
    mutationFn: (orgSlug, input: ItemInput) => createItem(orgSlug, input),
    invalidates: touched,
  });
}

export function useUpdateItem() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { itemId: string; input: Partial<ItemInput> }) =>
      updateItem(orgSlug, variables.itemId, variables.input),
    invalidates: touched,
  });
}

export function useSetItemActive() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { itemId: string; active: boolean }) =>
      setItemActive(orgSlug, variables.itemId, variables.active),
    invalidates: touched,
  });
}
