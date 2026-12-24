import { request } from "../../../../shared/api/request";
import { bodyWithFiles, filesForm } from "../../../../shared/components/Attachments";
import { isAccountsRoute, isEcommerceRoute, isProcurementRoute } from "../../../../shared/appContext";
import type {
  PurchaseOrder,
  PurchaseOrderWritePayload,
  Vendor,
  VendorStatus,
  VendorWritePayload,
} from "./types";

// Each app's own views (2026-12-17): Accounts', E-commerce's, else DMS Purchase's.
const base = (orgSlug: string) => {
  if (isAccountsRoute()) return `/api/v1/orgs/${orgSlug}/accounts`;
  if (isEcommerceRoute()) return `/api/v1/orgs/${orgSlug}/ecommerce`;
  if (isProcurementRoute()) return `/api/v1/orgs/${orgSlug}/procurement`;
  return `/api/v1/orgs/${orgSlug}/dms/purchase`;
};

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
  files?: File[],
): Promise<PurchaseOrder> {
  return request<PurchaseOrder>(`${base(orgSlug)}/purchase-orders/`, {
    method: "POST",
    body: bodyWithFiles(payload, files),
  });
}

export async function updatePurchaseOrder(
  orgSlug: string,
  poId: string,
  payload: Partial<PurchaseOrderWritePayload> & { remove_attachment_ids?: string[] },
  files?: File[],
): Promise<PurchaseOrder> {
  return request<PurchaseOrder>(`${base(orgSlug)}/purchase-orders/${poId}/`, {
    method: "PATCH",
    body: bodyWithFiles(payload, files),
  });
}

/** Files kept on an order later -- the PO hard copy, a signed scan (2026-12-18). */
export async function attachPurchaseOrderFiles(
  orgSlug: string,
  poId: string,
  files: File[],
): Promise<PurchaseOrder> {
  return request<PurchaseOrder>(`${base(orgSlug)}/purchase-orders/${poId}/attachments/`, {
    method: "POST",
    body: filesForm(files),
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
