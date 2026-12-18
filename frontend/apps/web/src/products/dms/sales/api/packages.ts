import { request } from "../../../../shared/api/request";
import type { CreatePackagePayload, PackableOrder, PackageRecord } from "./types";

const salesBase = (orgSlug: string) => `/api/v1/orgs/${orgSlug}/dms/sales`;

export async function fetchPackages(orgSlug: string): Promise<PackageRecord[]> {
  return request<PackageRecord[]>(`${salesBase(orgSlug)}/packages/`);
}

export async function fetchPackage(orgSlug: string, packageId: string): Promise<PackageRecord> {
  return request<PackageRecord>(`${salesBase(orgSlug)}/packages/${packageId}/`);
}

export async function fetchPackableOrders(
  orgSlug: string,
  customerId?: string,
): Promise<PackableOrder[]> {
  const suffix = customerId ? `?customer_id=${encodeURIComponent(customerId)}` : "";
  return request<PackableOrder[]>(`${salesBase(orgSlug)}/sales-orders/packable/${suffix}`);
}

export async function createPackage(
  orgSlug: string,
  payload: CreatePackagePayload,
): Promise<PackageRecord> {
  return request<PackageRecord>(`${salesBase(orgSlug)}/packages/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function voidPackage(
  orgSlug: string,
  packageId: string,
  reason: string,
): Promise<PackageRecord> {
  return request<PackageRecord>(`${salesBase(orgSlug)}/packages/${packageId}/void/`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}
