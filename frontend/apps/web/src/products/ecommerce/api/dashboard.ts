/** E-commerce -> Dashboard (2026-12-24): `GET /orgs/<org>/ecommerce/dashboard/?from=&to=`. */

import { request } from "../../../shared/api/request";
import { rangeQuery, type DateRange } from "../../../shared/components/PeriodFilter";
import type { PurchaseOrderStatus } from "../../dms/purchase/api/types";

export interface EcommerceDashboard {
  /** Online orders of the period, cancelled ones left out; values include GST. */
  orders: number;
  cancelled: number;
  value: string;
  average: string;
  units: number;
  /** The store as it is today, whatever the period. */
  products: number;
  out_of_stock: number;
  to_fix: number;
  products_to_fix: { id: string; name: string; problems: string[] }[];
  best_sellers: { product_id: string | null; item_name: string; quantity: number; value: string }[];
  recent_orders: {
    id: string;
    order_no: string;
    date: string;
    ordered_by: string;
    units: number;
    value: string;
    status: PurchaseOrderStatus;
  }[];
}

export function fetchEcommerceDashboard(
  orgSlug: string,
  range: DateRange,
): Promise<EcommerceDashboard> {
  return request<EcommerceDashboard>(
    `/api/v1/orgs/${orgSlug}/ecommerce/dashboard/${rangeQuery(range)}`,
  );
}
