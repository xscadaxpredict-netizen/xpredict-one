/**
 * INVENTORY -> STOCK (Step 1, 2026-12-22; plan `context/21-INVENTORY-BUILD-STEPS.md`).
 *
 *   GET  inventory/stock/                         Stock On Hand (+ total value)
 *   GET  inventory/stock/items/<id>/              an item's Stock tab
 *   GET  inventory/stock/movements/               the ledger, every item (?from=&to=)
 *   GET  inventory/stock/items/<id>/ledger/       the ledger of one item (?from=&to=)
 *   GET  POST inventory/adjustments/              Stock Adjustments
 *   GET  PUT DELETE inventory/adjustments/<id>/   one (PUT: draft or posted; DELETE: draft)
 *   POST inventory/adjustments/<id>/post/         post a draft (moves stock)
 *   POST inventory/adjustments/<id>/void/         void a posted one (reverses it)
 *   GET  POST PATCH inventory/settings/adjustment-reasons/
 *
 * Whole numbers; valued at the item's cost price (the owner: no average cost).
 */

import { request } from "../../../shared/api/request";

export type StockStatus = "IN_STOCK" | "LOW" | "OUT";

export interface StockRow {
  item_id: string;
  name: string;
  item_code: string;
  unit: string;
  is_active: boolean;
  on_hand: number;
  /** Promised on confirmed sales orders not invoiced yet; on hand less that; on POs. */
  committed: number;
  available: number;
  incoming: number;
  reorder_point: number | null;
  cost_price: string;
  value: string;
  status: StockStatus;
}

export interface StockOnHand {
  total_value: string;
  items: StockRow[];
}

export type MovementKind =
  | "OPENING"
  | "ADJUSTMENT"
  | "RECEIVE"
  | "PACKAGE"
  | "SALE"
  | "SALES_RETURN"
  | "VENDOR_RETURN"
  | "REVERSAL";

export interface Movement {
  id: string;
  movement_date: string;
  kind: MovementKind;
  kind_label: string;
  quantity: number;
  rate: string;
  value: string;
  balance_after: number;
  source_type: string;
  source_id: string | null;
  source_number: string;
  note: string;
  created_at: string;
}

export interface ItemStock {
  item_id: string;
  tracked: boolean;
  on_hand: number;
  /** Promised on confirmed sales orders not invoiced yet; on hand less that; on POs. */
  committed: number;
  available: number;
  incoming: number;
  reorder_point: number | null;
  cost_price: string;
  value: string;
  status: StockStatus;
  movements: Movement[];
}

export interface Ledger {
  item_id: string;
  name: string;
  unit: string;
  cost_price: string;
  opening: number;
  opening_value: string;
  closing: number;
  closing_value: string;
  rows: (Movement & { balance: number })[];
}

/** A movement in a list of many items', with that item's balance after it. */
export interface ItemMovement extends Movement {
  item: string;
  item_name: string;
  item_code: string;
  balance: number;
}

export interface AllMovements {
  rows: ItemMovement[];
  /** Older ones were left out. */
  more: boolean;
}

export type ReasonDirection = "INCREASE" | "DECREASE" | "BOTH";

export interface AdjustmentReason {
  id: string;
  name: string;
  direction: ReasonDirection;
  is_active: boolean;
  sort_order: number;
}

export type AdjustmentStatus = "DRAFT" | "POSTED" | "VOID";

export interface AdjustmentSummary {
  id: string;
  adjustment_no: string;
  adjustment_date: string;
  reason: string;
  reason_name: string;
  reference: string;
  status: AdjustmentStatus;
  line_count: number;
  quantity_change: number | null;
  value_change: string | null;
  created_at: string;
}

export interface AdjustmentLine {
  id: string;
  item: string;
  item_name: string;
  item_code: string;
  unit: string;
  quantity: number;
  rate: string;
  value: string;
}

export interface Adjustment {
  id: string;
  adjustment_no: string;
  adjustment_date: string;
  reason: string;
  reason_name: string;
  reference: string;
  notes: string;
  status: AdjustmentStatus;
  posted_at: string | null;
  /** Last corrected after it was posted. */
  edited_at: string | null;
  voided_at: string | null;
  void_reason: string;
  lines: AdjustmentLine[];
  created_at: string;
}

export interface AdjustmentInput {
  reason_id: string;
  adjustment_date: string;
  reference: string;
  notes: string;
  lines: { item_id: string; quantity: number }[];
  post: boolean;
}

const base = (orgSlug: string) => `/api/v1/orgs/${orgSlug}/inventory`;

export function fetchStockOnHand(orgSlug: string): Promise<StockOnHand> {
  return request<StockOnHand>(`${base(orgSlug)}/stock/`);
}

export function fetchItemStock(orgSlug: string, itemId: string): Promise<ItemStock> {
  return request<ItemStock>(`${base(orgSlug)}/stock/items/${itemId}/`);
}

const between = (from: string, to: string) => {
  const query = new URLSearchParams();
  if (from) query.set("from", from);
  if (to) query.set("to", to);
  return query.toString() ? `?${query.toString()}` : "";
};

export function fetchMovements(orgSlug: string, from: string, to: string): Promise<AllMovements> {
  return request<AllMovements>(`${base(orgSlug)}/stock/movements/${between(from, to)}`);
}

export function fetchLedger(
  orgSlug: string,
  itemId: string,
  from: string,
  to: string,
): Promise<Ledger> {
  return request<Ledger>(
    `${base(orgSlug)}/stock/items/${itemId}/ledger/${between(from, to)}`,
  );
}

export function fetchAdjustments(orgSlug: string): Promise<AdjustmentSummary[]> {
  return request<AdjustmentSummary[]>(`${base(orgSlug)}/adjustments/`);
}

export function fetchAdjustment(orgSlug: string, id: string): Promise<Adjustment> {
  return request<Adjustment>(`${base(orgSlug)}/adjustments/${id}/`);
}

export function createAdjustment(orgSlug: string, input: AdjustmentInput): Promise<Adjustment> {
  return request<Adjustment>(`${base(orgSlug)}/adjustments/`, {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function updateAdjustment(
  orgSlug: string,
  id: string,
  input: AdjustmentInput,
): Promise<Adjustment> {
  return request<Adjustment>(`${base(orgSlug)}/adjustments/${id}/`, {
    method: "PUT",
    body: JSON.stringify(input),
  });
}

export function deleteAdjustment(orgSlug: string, id: string): Promise<void> {
  return request<void>(`${base(orgSlug)}/adjustments/${id}/`, { method: "DELETE" });
}

export function postAdjustment(orgSlug: string, id: string): Promise<Adjustment> {
  return request<Adjustment>(`${base(orgSlug)}/adjustments/${id}/post/`, { method: "POST" });
}

export function voidAdjustment(orgSlug: string, id: string, reason: string): Promise<Adjustment> {
  return request<Adjustment>(`${base(orgSlug)}/adjustments/${id}/void/`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

export function fetchReasons(orgSlug: string): Promise<AdjustmentReason[]> {
  return request<AdjustmentReason[]>(`${base(orgSlug)}/settings/adjustment-reasons/`);
}

export function createReason(
  orgSlug: string,
  input: { name: string; direction: ReasonDirection },
): Promise<AdjustmentReason> {
  return request<AdjustmentReason>(`${base(orgSlug)}/settings/adjustment-reasons/`, {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function updateReason(
  orgSlug: string,
  id: string,
  input: Partial<Pick<AdjustmentReason, "name" | "direction" | "is_active">>,
): Promise<AdjustmentReason> {
  return request<AdjustmentReason>(`${base(orgSlug)}/settings/adjustment-reasons/${id}/`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}
