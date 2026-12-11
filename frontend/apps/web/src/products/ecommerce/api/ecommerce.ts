import type { Item } from "../../dms/items/api/items";
import type { PurchaseOrder } from "../../dms/purchase/api/types";
import { request } from "../../dms/shared/api/request";
import type { StoreCheckoutInput } from "./types";

export function fetchStoreCatalog(orgSlug: string): Promise<Item[]> {
  return request<Item[]>(`/api/v1/orgs/${orgSlug}/ecommerce/catalog/`);
}

export function placeStoreOrder(
  orgSlug: string,
  payload: StoreCheckoutInput,
): Promise<PurchaseOrder> {
  return request<PurchaseOrder>(`/api/v1/orgs/${orgSlug}/ecommerce/checkout/`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchMyOrders(orgSlug: string): Promise<PurchaseOrder[]> {
  return request<PurchaseOrder[]>(`/api/v1/orgs/${orgSlug}/ecommerce/my-orders/`);
}
