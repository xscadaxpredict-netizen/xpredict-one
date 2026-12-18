/**
 * Sales orders (the CO, 2026-11-28). No React in this file.
 *
 * Convert to sales order (from a sent quote) makes a DRAFT; a draft is edited
 * or deleted; Confirm confirms it, its quote and closes its enquiry; Void
 * undoes a confirmed one while nothing happened under it.
 */

import { isAccountsRoute } from "../../../../shared/appContext";
import { request } from "../../../../shared/api/request";
import type { NewSalesOrder, SalesOrder, SalesOrderUpdate, SiteChoice } from "./types";

// Each app's own views (2026-12-17): Accounts' sales orders call Accounts.
const base = (orgSlug: string) =>
  isAccountsRoute() ? `/api/v1/orgs/${orgSlug}/accounts` : `/api/v1/orgs/${orgSlug}/dms/sales`;

export async function fetchSalesOrders(orgSlug: string): Promise<SalesOrder[]> {
  return request<SalesOrder[]>(`${base(orgSlug)}/sales-orders/`);
}

/** New Sales Order: a DIRECT order, with no quote and no enquiry (2026-12-02). */
export async function createSalesOrder(orgSlug: string, body: NewSalesOrder): Promise<SalesOrder> {
  return request<SalesOrder>(`${base(orgSlug)}/sales-orders/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function fetchSalesOrder(orgSlug: string, orderId: string): Promise<SalesOrder> {
  return request<SalesOrder>(`${base(orgSlug)}/sales-orders/${orderId}/`);
}

export async function convertToSalesOrder(
  orgSlug: string,
  enquiryId: string | null,
  quoteId: string,
): Promise<SalesOrder> {
  // A quote with no enquiry has its own address (2026-12-02).
  const quotes = enquiryId ? `enquiries/${enquiryId}/quotations` : "quotations";
  return request<SalesOrder>(
    `${base(orgSlug)}/${quotes}/${quoteId}/convert/`,
    { method: "POST" },
  );
}

export async function updateSalesOrder(
  orgSlug: string,
  orderId: string,
  body: SalesOrderUpdate,
): Promise<SalesOrder> {
  return request<SalesOrder>(`${base(orgSlug)}/sales-orders/${orderId}/`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export async function deleteSalesOrder(orgSlug: string, orderId: string): Promise<void> {
  return request<void>(`${base(orgSlug)}/sales-orders/${orderId}/`, { method: "DELETE" });
}

/** `siteId`: an AMC order's site among the customer's; none makes a new site. */
export async function confirmSalesOrder(
  orgSlug: string,
  orderId: string,
  siteId: string | null = null,
): Promise<SalesOrder> {
  return request<SalesOrder>(`${base(orgSlug)}/sales-orders/${orderId}/confirm/`, {
    method: "POST",
    body: JSON.stringify({ site_id: siteId }),
  });
}

/** `confirm`: the caller has seen what voiding cancels (an AMC's scheduled visits). */
export async function voidSalesOrder(
  orgSlug: string,
  orderId: string,
  reason: string,
  confirm = false,
): Promise<SalesOrder> {
  return request<SalesOrder>(`${base(orgSlug)}/sales-orders/${orderId}/void/`, {
    method: "POST",
    body: JSON.stringify({ reason, confirm }),
  });
}

export async function fetchSiteChoices(orgSlug: string, orderId: string): Promise<SiteChoice[]> {
  return request<SiteChoice[]>(`${base(orgSlug)}/sales-orders/${orderId}/site-choices/`);
}
