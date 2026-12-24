/**
 * VENDOR RATINGS (the owner, 2026-12-19) -- Procurement owns them; Accounts
 * shows them and rates from a bill. Each app calls its own endpoints:
 * Procurement `/procurement/vendors/<id>/ratings/` (+ add / edit), Accounts
 * `/accounts/vendors/<id>/ratings/` (read) and `/accounts/bills/<id>/rating/`.
 */

import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { request } from "../../../shared/api/request";
import { isAccountsRoute, isProcurementRoute } from "../../../shared/appContext";
import { purchaseKeys } from "../../dms/purchase/api/keys";

export interface VendorRating {
  id: string;
  vendor_id: string;
  bill_id: string | null;
  bill_no: string;
  purchase_order_id: string | null;
  po_no: string;
  quality: number;
  delivery: number;
  price: number;
  service: number;
  /** Average of the four, e.g. "4.25". */
  overall: string;
  comment: string;
  created_at: string;
  updated_at: string;
}

export interface RatingScores {
  quality: number;
  delivery: number;
  price: number;
  service: number;
  comment: string;
}

export const SCORE_LABELS: { key: keyof Omit<RatingScores, "comment">; label: string; hint: string }[] = [
  { key: "quality", label: "Quality", hint: "Goods or service as ordered" },
  { key: "delivery", label: "Delivery", hint: "On time and complete" },
  { key: "price", label: "Price", hint: "Fair and competitive" },
  { key: "service", label: "Service", hint: "Communication and support" },
];

const ratingKeys = {
  all: () => ["ratings"] as const,
  vendor: (id: string) => ["ratings", "vendor", id] as const,
  bill: (id: string) => ["ratings", "bill", id] as const,
};

/** Ratings live in Procurement and Accounts only. */
export function ratingsShown(): boolean {
  return isAccountsRoute() || isProcurementRoute();
}

/** Only Procurement adds a rating with no bill, and edits one. */
export function ratingsEditable(): boolean {
  return isProcurementRoute();
}

function vendorRatingsUrl(orgSlug: string, vendorId: string): string {
  const app = isAccountsRoute() ? "accounts" : "procurement";
  return `/api/v1/orgs/${orgSlug}/${app}/vendors/${vendorId}/ratings/`;
}

export function useVendorRatings(vendorId: string) {
  return useOrgQuery({
    key: ratingKeys.vendor(vendorId),
    queryFn: (orgSlug) => request<VendorRating[]>(vendorRatingsUrl(orgSlug, vendorId)),
    enabled: Boolean(vendorId) && ratingsShown(),
  });
}

export function useBillRating(billId: string) {
  return useOrgQuery({
    key: ratingKeys.bill(billId),
    queryFn: (orgSlug) =>
      request<VendorRating | null>(`/api/v1/orgs/${orgSlug}/accounts/bills/${billId}/rating/`),
    enabled: Boolean(billId),
  });
}

// What changes when a rating is given: the ratings, the vendors' stars, the planner.
const invalidates = [ratingKeys.all(), purchaseKeys.vendors(), ["accounts", "bills"]] as const;

export function useRateFromBill() {
  return useOrgMutation({
    mutationFn: (orgSlug, { billId, scores }: { billId: string; scores: RatingScores }) =>
      request<VendorRating>(`/api/v1/orgs/${orgSlug}/accounts/bills/${billId}/rating/`, {
        method: "PUT",
        body: JSON.stringify(scores),
      }),
    invalidates: [...invalidates],
  });
}

export function useAddVendorRating() {
  return useOrgMutation({
    mutationFn: (orgSlug, { vendorId, scores }: { vendorId: string; scores: RatingScores }) =>
      request<VendorRating>(`/api/v1/orgs/${orgSlug}/procurement/vendors/${vendorId}/ratings/`, {
        method: "POST",
        body: JSON.stringify(scores),
      }),
    invalidates: [...invalidates],
  });
}

export function useUpdateVendorRating() {
  return useOrgMutation({
    mutationFn: (orgSlug, { ratingId, scores }: { ratingId: string; scores: RatingScores }) =>
      request<VendorRating>(`/api/v1/orgs/${orgSlug}/procurement/ratings/${ratingId}/`, {
        method: "PATCH",
        body: JSON.stringify(scores),
      }),
    invalidates: [...invalidates],
  });
}
