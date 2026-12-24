/** Procurement -> Dashboard (2026-12-24): `GET /orgs/<org>/procurement/dashboard/?from=&to=`. */

import { useOrgQuery } from "@xpredict/api-client";

import { request } from "../../shared/api/request";
import { rangeQuery, type DateRange } from "../../shared/components/PeriodFilter";

export interface ProcurementDashboard {
  /** Sent orders whose goods have not all arrived. */
  waiting: number;
  waiting_units: number;
  late: number;
  drafts: number;
  vendors: number;
  to_reorder: number;
  /** Of the period: orders sent to vendors, and their value with GST. */
  ordered: number;
  ordered_value: string;
  top_vendors: {
    id: string;
    name: string;
    orders: number;
    value: string;
    rating: number;
    rating_count: number;
  }[];
  waiting_orders: {
    id: string;
    po_no: string;
    vendor: string;
    po_date: string;
    expected: string | null;
    days_late: number;
    units: number;
  }[];
  items_to_reorder: {
    item_id: string;
    name: string;
    on_hand: number;
    reorder_point: number;
    incoming: number;
    status: "LOW" | "OUT";
  }[];
}

/** Always asked again on opening: receiving and selling change these in other apps. */
export function useProcurementDashboard(range: DateRange) {
  return useOrgQuery({
    key: ["procurement", "dashboard", range.from ?? "", range.to ?? ""],
    queryFn: (orgSlug) =>
      request<ProcurementDashboard>(
        `/api/v1/orgs/${orgSlug}/procurement/dashboard/${rangeQuery(range)}`,
      ),
    staleTime: 0,
  });
}
