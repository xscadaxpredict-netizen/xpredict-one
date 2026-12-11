import { request } from "../../dms/shared/api/request";
import type { Item, PackageRecord } from "./types";

export function fetchInventoryItems(orgSlug: string): Promise<Item[]> {
  return request<Item[]>(`/api/v1/orgs/${orgSlug}/inventory/items/`);
}

export function fetchInventoryPackages(orgSlug: string): Promise<PackageRecord[]> {
  return request<PackageRecord[]>(`/api/v1/orgs/${orgSlug}/inventory/packages/`);
}
