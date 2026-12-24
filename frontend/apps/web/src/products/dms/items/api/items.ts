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
 * WHO SEES AN ITEM (R3, the owner 2026-12-18): the owner every one; at the
 * organisation, the organisation's own; at a territory, its own and the
 * organisation's SHARED ones. The quote form keeps reading active items from
 * `sales/products/` (narrowed to a record's territory with `?territory=`).
 */

import { request } from "../../../../shared/api/request";
import {
  isAccountsRoute,
  isEcommerceRoute,
  isInventoryRoute,
  isProcurementRoute,
  isSmsRoute,
} from "../../../../shared/appContext";
import type { ProductPreset } from "../../sales/api/types";

export type ItemType = "GOODS" | "SERVICE";

export interface Item extends ProductPreset {
  /** The app it was made in (2026-12-24). */
  source_app?: string;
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
  /** On hand from Inventory's stock ledger (a number there); null when untracked. */
  stock_on_hand: string | number | null;
  /** Inventory only (2026-12-22): on hand x cost price; null when untracked. */
  stock_value?: string | null;
  /** Inventory only: promised on confirmed sales orders not invoiced yet. */
  committed?: number;
  /** Where it is filed: the organisation's name for an organisation item. */
  territory_name: string;
  /** R3: the organisation shares it with every territory. */
  shared: boolean;
  /** R3: whether YOU may change it -- a shared item is read-only from a territory. */
  editable: boolean;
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
  /** R3: shared with every territory -- an organisation item only. */
  shared?: boolean;
  /** R3, New Item only, the owner's to choose: where it is filed (null: the organisation). */
  territory?: string | null;
  remove_image?: boolean;
  is_sellable: boolean;
  /** The selling price. */
  base_price: string;
  gst_rate: string;
  sales_description: string;
  is_purchasable: boolean;
  cost_price: string;
  purchase_description: string;
  /** Inventory app only (2026-12-22): goods only; ask the stock details when ticked. */
  track_inventory?: boolean;
  /** Whole number; sent once, when tracking starts. */
  opening_stock?: string;
  reorder_point?: string;
}

/**
 * Which app's item endpoint this page reads. Each app answers differently (Inventory adds
 * real stock and value), so the cache keeps one copy per app (`itemKeys.list()`).
 */
export function itemsApp():
  | "sms"
  | "accounts"
  | "ecommerce"
  | "inventory"
  | "procurement"
  | "dms" {
  if (isSmsRoute()) return "sms";
  if (isAccountsRoute()) return "accounts";
  if (isEcommerceRoute()) return "ecommerce";
  if (isInventoryRoute()) return "inventory";
  // Procurement only adds one, from a purchase order (2026-12-24).
  if (isProcurementRoute()) return "procurement";
  return "dms";
}

const base = (orgSlug: string) => {
  const app = itemsApp();
  return app === "dms"
    ? `/api/v1/orgs/${orgSlug}/dms/sales/items`
    : `/api/v1/orgs/${orgSlug}/${app}/items`;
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
