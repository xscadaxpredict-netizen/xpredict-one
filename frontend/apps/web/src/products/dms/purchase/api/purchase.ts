import { request } from "../../shared/api/request";
import type {
  PurchaseOrder,
  PurchaseOrderWritePayload,
  Vendor,
  VendorStatus,
  VendorWritePayload,
} from "./types";

const base = (orgSlug: string) => `/api/v1/orgs/${orgSlug}/dms/purchase`;

export async function fetchVendors(orgSlug: string, status?: string): Promise<Vendor[]> {
  const qs = status ? `?status=${encodeURIComponent(status)}` : "";
  return request<Vendor[]>(`${base(orgSlug)}/vendors/${qs}`);
}

export async function fetchVendor(orgSlug: string, vendorId: string): Promise<Vendor> {
  return request<Vendor>(`${base(orgSlug)}/vendors/${vendorId}/`);
}

export async function createVendor(
  orgSlug: string,
  payload: VendorWritePayload,
): Promise<Vendor> {
  return request<Vendor>(`${base(orgSlug)}/vendors/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateVendor(
  orgSlug: string,
  vendorId: string,
  payload: Partial<VendorWritePayload>,
): Promise<Vendor> {
  return request<Vendor>(`${base(orgSlug)}/vendors/${vendorId}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function setVendorStatus(
  orgSlug: string,
  vendorId: string,
  status: VendorStatus,
): Promise<Vendor> {
  return request<Vendor>(`${base(orgSlug)}/vendors/${vendorId}/status/`, {
    method: "POST",
    body: JSON.stringify({ status }),
  });
}

export async function fetchPurchaseOrders(orgSlug: string): Promise<PurchaseOrder[]> {
  return request<PurchaseOrder[]>(`${base(orgSlug)}/purchase-orders/`);
}

export async function fetchPurchaseOrder(orgSlug: string, poId: string): Promise<PurchaseOrder> {
  return request<PurchaseOrder>(`${base(orgSlug)}/purchase-orders/${poId}/`);
}

export async function createPurchaseOrder(
  orgSlug: string,
  payload: PurchaseOrderWritePayload,
): Promise<PurchaseOrder> {
  return request<PurchaseOrder>(`${base(orgSlug)}/purchase-orders/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updatePurchaseOrder(
  orgSlug: string,
  poId: string,
  payload: Partial<PurchaseOrderWritePayload>,
): Promise<PurchaseOrder> {
  return request<PurchaseOrder>(`${base(orgSlug)}/purchase-orders/${poId}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deletePurchaseOrder(orgSlug: string, poId: string): Promise<void> {
  await request<void>(`${base(orgSlug)}/purchase-orders/${poId}/`, { method: "DELETE" });
}

export async function sendPurchaseOrder(orgSlug: string, poId: string): Promise<PurchaseOrder> {
  return request<PurchaseOrder>(`${base(orgSlug)}/purchase-orders/${poId}/send/`, {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export async function cancelPurchaseOrder(
  orgSlug: string,
  poId: string,
  reason: string,
): Promise<PurchaseOrder> {
  return request<PurchaseOrder>(`${base(orgSlug)}/purchase-orders/${poId}/cancel/`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}
