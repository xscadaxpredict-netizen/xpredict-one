import { request } from "../../dms/shared/api/request";
import type { PurchaseOrder, Vendor } from "./types";

export function fetchProcurementOrders(orgSlug: string): Promise<PurchaseOrder[]> {
  return request<PurchaseOrder[]>(`/api/v1/orgs/${orgSlug}/procurement/orders/`);
}

export function fetchProcurementVendors(orgSlug: string): Promise<Vendor[]> {
  return request<Vendor[]>(`/api/v1/orgs/${orgSlug}/procurement/vendors/`);
}
