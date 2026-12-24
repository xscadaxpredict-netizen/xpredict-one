/** Inventory's words (Step 1, 2026-12-22): stock status, movement signs, record links. */

import { rupees } from "../../dms/sales/components/salesWords";
import type { AdjustmentStatus, Movement, StockStatus } from "../api/stock";

export const STOCK_STATUS: Record<StockStatus, { label: string; tone: "good" | "warn" | "bad" }> = {
  IN_STOCK: { label: "In stock", tone: "good" },
  LOW: { label: "Low stock", tone: "warn" },
  OUT: { label: "Out of stock", tone: "bad" },
};

export const ADJUSTMENT_STATUS: Record<
  AdjustmentStatus,
  { label: string; tone: "good" | "warn" | "bad" | undefined }
> = {
  DRAFT: { label: "Draft", tone: undefined },
  POSTED: { label: "Posted", tone: "good" },
  VOID: { label: "Void", tone: "bad" },
};

/** +12 / −5 -- a stock change with its sign. */
export function signed(quantity: number): string {
  if (quantity > 0) return `+${quantity.toLocaleString("en-IN")}`;
  if (quantity < 0) return `−${Math.abs(quantity).toLocaleString("en-IN")}`;
  return "0";
}

/** −₹2,000.00 -- money that can be negative, the sign in front of the ₹. */
export function money(value: number | string): string {
  const n = Number(value);
  return n < 0 ? `−${rupees(Math.abs(n))}` : rupees(n);
}

/** Today as the date fields want it. */
export function today(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
}

export function whole(quantity: number | null | undefined): string {
  return quantity === null || quantity === undefined ? "—" : quantity.toLocaleString("en-IN");
}

/**
 * The document that moved it, by its number. Opening stock has none: its row keeps the
 * item's own code, which would read as a document here.
 */
export function documentNo(movement: Movement): string {
  return movement.source_type === "item" ? "" : movement.source_number;
}

/** Where a movement's document opens, inside the Inventory app; null when it has no page. */
export function movementLink(orgSlug: string, movement: Movement): string | null {
  if (!movement.source_id) return null;
  if (movement.source_type === "adjustment")
    return `/${orgSlug}/inventory/stock/adjustments/${movement.source_id}`;
  // Sales move stock from Accounts (2026-12-22): the invoice, the sales return.
  if (movement.source_type === "invoice")
    return `/${orgSlug}/accounts/sales/invoices/${movement.source_id}`;
  if (movement.source_type === "receive")
    return `/${orgSlug}/inventory/inbound/receives/${movement.source_id}`;
  if (movement.source_type === "sales_return")
    return `/${orgSlug}/accounts/sales/returns/${movement.source_id}`;
  return null;
}
