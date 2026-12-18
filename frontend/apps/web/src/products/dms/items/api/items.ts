/**
 * DMS -> ITEMS (the owner, 2026-11-27): the master list of everything DMS
 * sells, grown from the Product Catalog.
 *
 *   GET   sales/items/              every item you may see (dms.item.view)
 *   POST  sales/items/              New Item (dms.item.create)
 *   GET   sales/items/<id>/         one item
 *   PATCH sales/items/<id>/         Edit Item (dms.item.update)
 *   POST  sales/items/<id>/status/  {active} (dms.item.deactivate)
 *
 * Who sees an item is the territory tree plus Items' sharing default (the
 * organisation's items for everyone, a territory's for its part of the tree),
 * fixed on the server until the Sharing tab makes it editable. The quote form
 * keeps reading active items from `sales/products/`.
 */

import { request } from "../../../../shared/api/request";
import { isAccountsRoute, isEcommerceRoute, isSmsRoute } from "../../../../shared/appContext";
import type { ProductPreset } from "../../sales/api/types";

export type ItemType = "GOODS" | "SERVICE";

export interface Item extends ProductPreset {
  item_code: string | null;
  item_type: ItemType;
  unit: string;
  is_active: boolean;
  /** How many quotes have a line for it. */
  quote_count: number;
  /** Inventory (2026-11-27, no accounts): goods only; tracking stays on once started. */
  track_inventory: boolean;
  /** Set when tracking starts, fixed after. */
  opening_stock: string | null;
  reorder_point: string | null;
  /** The opening stock until stock movements are decided; null when untracked. */
  stock_on_hand: string | null;
  /** Where it is filed: the organisation's name for a company-wide item. */
  territory_name: string;
  created_at: string;
  updated_at: string;
}

/** What New Item / Edit sends (2026-11-27: sales and purchase information). */
export interface ItemInput {
  name: string;
  item_code: string;
  item_type: ItemType;
  unit: string;
  hsn: string;
  /** A new image, or null to keep the one it has. */
  image: File | null;
  remove_image?: boolean;
  is_sellable: boolean;
  /** The selling price. */
  base_price: string;
  gst_rate: string;
  sales_description: string;
  is_purchasable: boolean;
  cost_price: string;
  purchase_description: string;
  track_inventory: boolean;
  opening_stock: string;
  reorder_point: string;
}

const base = (orgSlug: string) => {
  if (isSmsRoute()) return `/api/v1/orgs/${orgSlug}/sms/items`;
  if (isAccountsRoute()) return `/api/v1/orgs/${orgSlug}/accounts/items`;
  if (isEcommerceRoute()) return `/api/v1/orgs/${orgSlug}/ecommerce/items`;
  return `/api/v1/orgs/${orgSlug}/dms/sales/items`;
};

/** Multipart, because an image may travel with it. */
function formOf(input: Partial<ItemInput>): FormData {
  const form = new FormData();
  for (const [key, value] of Object.entries(input)) {
    if (value === undefined || value === null) continue;
    if (value instanceof File) form.append(key, value);
    else form.append(key, String(value));
  }
  return form;
}

export function fetchItems(orgSlug: string): Promise<Item[]> {
  return request<Item[]>(`${base(orgSlug)}/`);
}

export function createItem(orgSlug: string, input: ItemInput): Promise<Item> {
  return request<Item>(`${base(orgSlug)}/`, { method: "POST", body: formOf(input) });
}

export function updateItem(orgSlug: string, itemId: string, input: Partial<ItemInput>): Promise<Item> {
  return request<Item>(`${base(orgSlug)}/${itemId}/`, { method: "PATCH", body: formOf(input) });
}

export function setItemActive(orgSlug: string, itemId: string, active: boolean): Promise<Item> {
  return request<Item>(`${base(orgSlug)}/${itemId}/status/`, {
    method: "POST",
    body: JSON.stringify({ active }),
  });
}
