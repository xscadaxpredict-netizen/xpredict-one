/**
 * The words and lists of DMS -> Items (2026-11-27), in one place for the list,
 * the panel, the form and the quote picker.
 */

import type { ItemType } from "./api/items";

export const ITEM_TYPE_LABEL: Record<ItemType, string> = { GOODS: "Goods", SERVICE: "Service" };

/** The server's list (`ITEM_UNITS`); keep the two in step. */
export const UNITS = ["nos", "set", "kg", "litre", "metre", "hour", "visit", "year"] as const;

export const GST_RATES = ["18", "12", "5", "28", "0"] as const;

/** ₹ 1,20,000 -- Indian grouping, no paise for whole rupees. */
export function rupees(value: number | string): string {
  const amount = Number(value);
  return `₹ ${amount.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
}

/** 25 -- a quantity without trailing ".00". */
export function quantity(value: number | string): string {
  return Number(value).toLocaleString("en-IN", { maximumFractionDigits: 2 });
}

/** At or below the reorder point (2026-11-27). */
export function isLowStock(item: {
  stock_on_hand: string | number | null;
  reorder_point: string | null;
}): boolean {
  return (
    item.stock_on_hand !== null &&
    item.reorder_point !== null &&
    Number(item.stock_on_hand) <= Number(item.reorder_point)
  );
}

/** HSN for goods, SAC for a service. */
export function taxCodeName(type: ItemType): "HSN" | "SAC" {
  return type === "SERVICE" ? "SAC" : "HSN";
}
