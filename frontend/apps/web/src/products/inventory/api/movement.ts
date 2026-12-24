/**
 * INVENTORY -> goods arriving, packages going out, Home and Reports (2026-12-23).
 *
 *   GET  inventory/receivable-orders/        sent POs with goods still to arrive
 *   GET  POST inventory/receives/            goods receives (POST may carry files)
 *   POST inventory/receives/<id>/void/
 *   GET  inventory/shipments/                packages, each with its shipment
 *   POST inventory/packages/<id>/ship/
 *   PATCH DELETE inventory/shipments/<id>/   transport details; cancel
 *   POST inventory/shipments/<id>/deliver/
 *   GET  inventory/dashboard/
 *   GET  inventory/reports/stock-summary/   (?from=&to=)
 */

import { request } from "../../../shared/api/request";
import { bodyWithFiles, type AttachedFile } from "../../../shared/components/Attachments";
import type { PackageRecord } from "../../dms/sales/api/types";
import type { ItemMovement, StockRow } from "./stock";

export interface ReceivableLine {
  purchase_order_item_id: string;
  item_id: string;
  item_name: string;
  item_code: string;
  unit: string;
  tracked: boolean;
  ordered: number;
  accepted: number;
  rejected: number;
  pending: number;
}

export interface ReceivableOrder {
  id: string;
  po_no: string;
  po_date: string;
  expected_delivery_date: string | null;
  vendor_name: string;
  receive_status: "NOT_RECEIVED" | "PARTIALLY_RECEIVED";
  lines: ReceivableLine[];
}

export interface GoodsReceive {
  id: string;
  receive_no: string;
  status: "RECEIVED" | "VOID";
  receive_date: string;
  purchase_order_id: string | null;
  po_no: string;
  vendor_name: string;
  challan_no: string;
  notes: string;
  /** The bill that brought these goods in, when nobody received them first. */
  bill_id: string | null;
  bill_no: string;
  voided_at: string | null;
  void_reason: string;
  lines: {
    id: string;
    item: string;
    item_name: string;
    unit: string;
    tracked: boolean;
    ordered: number | null;
    accepted: number;
    rejected: number;
    reject_reason: string;
    rate: string;
  }[];
  attachments: AttachedFile[];
  created_at: string;
}

export interface ReceiveInput {
  purchase_order_id: string;
  receive_date: string;
  challan_no: string;
  notes: string;
  lines: {
    purchase_order_item_id: string;
    accepted: number;
    rejected: number;
    reject_reason: string;
  }[];
}

/** What the delivery challan says, frozen when the goods left (GST Rule 55). */
export interface Challan {
  consignor: {
    name: string;
    address: string;
    state: string;
    state_code: string;
    gstin: string;
    pan: string;
    phone: string;
    email: string;
  };
  consignee: {
    name: string;
    gstin: string;
    billing_address: string;
    shipping_address: string;
    contact_person: string;
    phone: string;
  };
  place_of_supply: string;
  place_of_supply_code: string;
  is_supply: boolean;
  tax_mode: "INTRA" | "INTER";
  order_no: string;
  order_date: string;
  customer_reference: string;
  invoice_no: string;
  invoice_date: string | null;
  lines: {
    description: string;
    hsn: string;
    quantity: number;
    unit: string;
    rate: string;
    taxable: string;
    gst_rate: string;
    cgst: string;
    sgst: string;
    igst: string;
    total: string;
  }[];
  subtotal: string;
  cgst: string;
  sgst: string;
  igst: string;
  round_off: string;
  total: string;
}

export type TransportMode = "ROAD" | "RAIL" | "AIR" | "SHIP";

export interface Shipment {
  id: string;
  status: "SHIPPED" | "DELIVERED";
  shipped_on: string;
  /** Null on a shipment made before challans were numbered. */
  challan_no: string | null;
  challan: Challan | Record<string, never>;
  reason: string;
  reason_label: string;
  mode: TransportMode;
  mode_label: string;
  transporter: string;
  transporter_id: string;
  vehicle_no: string;
  lr_no: string;
  lr_date: string | null;
  eway_bill_no: string;
  /** Worth over the e-way bill limit, still on the road, and no number yet. */
  eway_bill_needed: boolean;
  boxes: number | null;
  weight: string;
  notes: string;
  delivered_on: string | null;
  received_by: string;
}

export interface ShippablePackage extends PackageRecord {
  shipment: Shipment | null;
  cancelled_challans: string[];
}

/** What may still change while the goods are on the road. */
export type TransportInput = Pick<
  Shipment,
  | "mode"
  | "transporter"
  | "transporter_id"
  | "vehicle_no"
  | "lr_no"
  | "lr_date"
  | "eway_bill_no"
  | "boxes"
  | "weight"
  | "notes"
>;

export interface ShipInput extends TransportInput {
  shipped_on: string;
  reason: string;
  /** Only when the customer's state is not known; "" leaves it to the server. */
  place_of_supply: string;
}

export interface InventoryDashboard {
  stock_value: string;
  items_tracked: number;
  low_stock: number;
  out_of_stock: number;
  to_receive_orders: number;
  to_receive_units: number;
  to_ship: number;
  in_transit: number;
  needs_stock: StockRow[];
  recent: ItemMovement[];
}

export interface StockSummary {
  total_value: string;
  rows: {
    item_id: string;
    name: string;
    item_code: string;
    unit: string;
    opening: number;
    quantity_in: number;
    quantity_out: number;
    closing: number;
    cost_price: string;
    value: string;
  }[];
}

const base = (orgSlug: string) => `/api/v1/orgs/${orgSlug}/inventory`;

const between = (from: string, to: string) => {
  const query = new URLSearchParams();
  if (from) query.set("from", from);
  if (to) query.set("to", to);
  const tail = query.toString();
  return tail ? `?${tail}` : "";
};

export const fetchReceivableOrders = (org: string) =>
  request<ReceivableOrder[]>(`${base(org)}/receivable-orders/`);

export const fetchReceives = (org: string) => request<GoodsReceive[]>(`${base(org)}/receives/`);

export const createReceive = (org: string, input: ReceiveInput, files: File[]) =>
  request<GoodsReceive>(`${base(org)}/receives/`, {
    method: "POST",
    body: bodyWithFiles(input, files),
  });

export const voidReceive = (org: string, id: string, reason: string) =>
  request<GoodsReceive>(`${base(org)}/receives/${id}/void/`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });

export const fetchShipments = (org: string) =>
  request<ShippablePackage[]>(`${base(org)}/shipments/`);

export const shipPackage = (org: string, packageId: string, input: ShipInput) =>
  request<Shipment>(`${base(org)}/packages/${packageId}/ship/`, {
    method: "POST",
    body: JSON.stringify(input),
  });

export const updateTransport = (org: string, shipmentId: string, input: TransportInput) =>
  request<Shipment>(`${base(org)}/shipments/${shipmentId}/`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });

export const deliverShipment = (
  org: string,
  shipmentId: string,
  input: { delivered_on: string; received_by: string },
) =>
  request<Shipment>(`${base(org)}/shipments/${shipmentId}/deliver/`, {
    method: "POST",
    body: JSON.stringify(input),
  });

export const cancelShipment = (org: string, shipmentId: string) =>
  request<void>(`${base(org)}/shipments/${shipmentId}/`, { method: "DELETE" });

export const fetchDashboard = (org: string) =>
  request<InventoryDashboard>(`${base(org)}/dashboard/`);

export const fetchStockSummary = (org: string, from: string, to: string) =>
  request<StockSummary>(`${base(org)}/reports/stock-summary/${between(from, to)}`);
