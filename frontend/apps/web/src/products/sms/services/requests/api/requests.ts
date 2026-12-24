/**
 * SERVICES -> REQUESTS (the owner, 2026-12-01): a customer's ask for service,
 * raised by staff for now (a customer portal later).
 *
 *   GET    site-services/requests/                     the list, newest first (sms.request.view)
 *   POST   site-services/requests/                     New Request (sms.request.create)
 *   GET    site-services/requests/<id>/                one request
 *   PATCH  site-services/requests/<id>/                Edit (sms.request.update), open requests only
 *   DELETE site-services/requests/<id>/                Delete (sms.request.delete), New only
 *   POST   site-services/requests/<id>/status/         move it along: Cancel is sms.request.cancel,
 *                                                       every other move sms.request.update
 *   GET    site-services/requests/choices/<kind>/      the form's pickers: asset | customer | contact
 */

import { request } from "../../../../../shared/api/request";
import { servicesApiPrefix } from "../../../../../shared/appContext";
import type { Address } from "../../../../dms/sales/api/types";
import type { CustomerChoice, ContactChoice, Named } from "../../assets/api/assets";

export type RequestStatus = "NEW" | "IN_PROGRESS" | "COMPLETED" | "CANCELLED";
export type RequestType = "BREAKDOWN" | "INSTALLATION" | "GENERAL_SERVICE" | "OTHER";
export type RequestPriority = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
export type RaisedVia = "PHONE" | "WHATSAPP" | "EMAIL" | "SITE_VISIT" | "OTHER";
export type PreferredTime = "ANY" | "MORNING" | "AFTERNOON" | "EVENING";

export interface RequestAssetSummary extends Named {
  serial_number: string;
  item_name: string;
}

export interface RequestHistoryEntry {
  at: string;
  by: string;
  by_name: string;
  to: RequestStatus;
  from?: RequestStatus;
  reason?: string;
}

export interface ServiceRequest {
  owner?: { id: string; name: string } | null;
  id: string;
  request_no: string;
  summary: string;
  description: string;
  request_type: RequestType;
  priority: RequestPriority;
  raised_via: RaisedVia;
  customer: Named;
  contact: Named | null;
  /** The customer's display name: what lists show. */
  party_name: string;
  assets: RequestAssetSummary[];
  address: Address;
  due_date: string | null;
  preferred_date: string | null;
  preferred_time: PreferredTime;
  status: RequestStatus;
  /** An open request past its due date, worked out by the server on India's date. */
  is_overdue: boolean;
  completed_at: string | null;
  cancelled_at: string | null;
  cancel_reason: string;
  history: RequestHistoryEntry[];
  /** ITS WORK ORDER (2026-12-02): the live one (not cancelled); it follows it. */
  work_order: { id: string; wo_no: string; status: string } | null;
  territory_id: string;
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

/** What New Request / Edit sends. Dates are `YYYY-MM-DD` or null. */
export interface RequestInput extends Address {
  owner_user_id?: string | null;
  summary: string;
  description: string;
  request_type: RequestType;
  priority: RequestPriority;
  raised_via: RaisedVia;
  customer_id: string | null;
  contact_id: string | null;
  asset_ids: string[];
  due_date: string | null;
  preferred_date: string | null;
  preferred_time: PreferredTime;
}

/** An asset the form offers: whose it is and where it stands come with it. */
export interface RequestAssetChoice extends Named {
  serial_number: string;
  item_name: string;
  customer: Named | null;
  contact: Named | null;
  address: Address;
}

const base = (orgSlug: string) => `${servicesApiPrefix(orgSlug)}/requests`;

/** What the list may be narrowed to: one asset's, customer's or contact's requests. */
export interface RequestFilters {
  asset_id?: string;
  customer_id?: string;
  contact_id?: string;
}

export function fetchRequests(
  orgSlug: string,
  filters: RequestFilters = {},
): Promise<ServiceRequest[]> {
  const query = new URLSearchParams(
    Object.entries(filters).filter((entry): entry is [string, string] => Boolean(entry[1])),
  ).toString();
  return request<ServiceRequest[]>(`${base(orgSlug)}/${query ? `?${query}` : ""}`);
}

export function createRequest(orgSlug: string, input: RequestInput): Promise<ServiceRequest> {
  return request<ServiceRequest>(`${base(orgSlug)}/`, {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function updateRequest(
  orgSlug: string,
  requestId: string,
  input: Partial<RequestInput>,
): Promise<ServiceRequest> {
  return request<ServiceRequest>(`${base(orgSlug)}/${requestId}/`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export function deleteRequest(orgSlug: string, requestId: string): Promise<void> {
  return request<void>(`${base(orgSlug)}/${requestId}/`, { method: "DELETE" });
}

export function setRequestStatus(
  orgSlug: string,
  requestId: string,
  status: RequestStatus,
  reason = "",
): Promise<ServiceRequest> {
  return request<ServiceRequest>(`${base(orgSlug)}/${requestId}/status/`, {
    method: "POST",
    body: JSON.stringify({ status, reason }),
  });
}

/** The server sends at most 50, matching `search`: the picker asks again as you type. */
export function fetchRequestAssetChoices(
  orgSlug: string,
  search: string,
  customerId: string | null = null,
): Promise<RequestAssetChoice[]> {
  // CUSTOMER FIRST (2026-12-03): only that customer's machines.
  const query = new URLSearchParams({ search, ...(customerId ? { customer_id: customerId } : {}) });
  return request<RequestAssetChoice[]>(`${base(orgSlug)}/choices/asset/?${query.toString()}`);
}

export function fetchRequestCustomerChoices(
  orgSlug: string,
  search: string,
): Promise<CustomerChoice[]> {
  const query = new URLSearchParams({ search });
  return request<CustomerChoice[]>(`${base(orgSlug)}/choices/customer/?${query.toString()}`);
}

export function fetchRequestContactChoices(
  orgSlug: string,
  search: string,
): Promise<ContactChoice[]> {
  const query = new URLSearchParams({ search });
  return request<ContactChoice[]>(`${base(orgSlug)}/choices/contact/?${query.toString()}`);
}
