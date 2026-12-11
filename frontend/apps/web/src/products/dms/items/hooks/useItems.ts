/**
 * Server state for DMS -> Items. A change refreshes the list AND the quote
 * form's item picker (`salesKeys.products()`), which reads the same items.
 */

import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { ecommerceKeys } from "../../../ecommerce/api/keys";
import { salesKeys } from "../../sales/api/keys";
import { createItem, fetchItems, setItemActive, updateItem, type ItemInput } from "../api/items";

export const itemKeys = {
  all: () => ["dms", "items"] as const,
};

const touched = [itemKeys.all(), salesKeys.products(), ecommerceKeys.catalog()];

export function useItems() {
  return useOrgQuery({ key: itemKeys.all(), queryFn: (orgSlug) => fetchItems(orgSlug) });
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
