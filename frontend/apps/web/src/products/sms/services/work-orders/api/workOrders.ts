/**
 * SERVICES -> WORK ORDERS (the owner, 2026-12-02): the job itself -- made
 * directly, or by converting a request (and later from an AMC plan).
 *
 *   GET    site-services/work-orders/                   the list, newest first (sms.work_order.view)
 *   POST   site-services/work-orders/                   a work order made directly (sms.work_order.create)
 *   GET    site-services/work-orders/<id>/              one work order
 *   PATCH  site-services/work-orders/<id>/              Edit (sms.work_order.update), open ones only
 *   DELETE site-services/work-orders/<id>/              Delete (sms.work_order.delete), New only
 *   POST   site-services/work-orders/<id>/status/       move it along: Cancel is sms.work_order.cancel,
 *                                                        every other move sms.work_order.update
 *   GET    site-services/work-orders/choices/<kind>/    the form's pickers: asset | customer | contact | item
 *   POST   site-services/requests/<id>/convert/         Convert to work order (request view + work_order.create);
 *                                                        the body is New Work Order's form, filled in from the request
 */

import { request } from "../../../../../shared/api/request";
import { servicesApiPrefix } from "../../../../../shared/appContext";
import type { Address, LineType, ProductPreset, QuotationItem } from "../../../../dms/sales/api/types";
import type { CustomerChoice, ContactChoice, Named } from "../../assets/api/assets";
import type {
  PreferredTime,
  RequestAssetChoice,
  RequestAssetSummary,
  RequestPriority,
  RequestType,
} from "../../requests/api/requests";

export type WorkOrderStatus = "NEW" | "IN_PROGRESS" | "COMPLETED" | "CANCELLED";

export interface WorkOrderHistoryEntry {
  at: string;
  by: string;
  by_name: string;
  to: WorkOrderStatus;
  from?: WorkOrderStatus;
  reason?: string;
}

/**
 * A service or part on a work order: the quote's line, with its type and total.
 * Its prices are null when the work order is seen `only_by_visit`.
 */
export interface WorkOrderLine extends Omit<
  QuotationItem,
  "base_price" | "margin" | "gst_rate"
> {
  base_price: number | null;
  margin: number | null;
  gst_rate: number | null;
  line_type: LineType;
  total_amount: number | null;
}

export interface WorkOrder {
  owner?: { id: string; name: string } | null;
  id: string;
  wo_no: string;
  /** The request it was made from (`in_sight`: may be opened); null for one made directly. */
  request: { id: string; request_no: string; in_sight: boolean } | null;
  summary: string;
  description: string;
  work_type: RequestType;
  priority: RequestPriority;
  customer: Named;
  contact: Named | null;
  party_name: string;
  assets: RequestAssetSummary[];
  address: Address;
  due_date: string | null;
  preferred_date: string | null;
  preferred_time: PreferredTime;
  items: WorkOrderLine[];
  /** Services and parts, with tax; null when seen `only_by_visit`. */
  amount: number | null;
  /**
   * Seen only because of a visit the person (or somebody below them) goes on
   * (the owner, 2026-12-26): to read, never to change, and without prices.
   */
  only_by_visit: boolean;
  status: WorkOrderStatus;
  is_overdue: boolean;
  completed_at: string | null;
  cancelled_at: string | null;
  cancel_reason: string;
  history: WorkOrderHistoryEntry[];
  territory_id: string;
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

/** What New Work Order / Edit sends. `items` replaces the lines. */
export interface WorkOrderInput extends Address {
  owner_user_id?: string | null;
  summary: string;
  description: string;
  work_type: RequestType;
  priority: RequestPriority;
  customer_id: string | null;
  contact_id: string | null;
  asset_ids: string[];
  due_date: string | null;
  preferred_date: string | null;
  preferred_time: PreferredTime;
  /** A line already on the work order keeps its `id` (a new line's is unknown to the server). */
  items: Omit<QuotationItem, "item_name">[];
}

const base = (orgSlug: string) => `${servicesApiPrefix(orgSlug)}/work-orders`;

export function fetchWorkOrders(orgSlug: string): Promise<WorkOrder[]> {
  return request<WorkOrder[]>(`${base(orgSlug)}/`);
}

export function createWorkOrder(orgSlug: string, input: WorkOrderInput): Promise<WorkOrder> {
  return request<WorkOrder>(`${base(orgSlug)}/`, { method: "POST", body: JSON.stringify(input) });
}

export function updateWorkOrder(
  orgSlug: string,
  workOrderId: string,
  input: Partial<WorkOrderInput>,
): Promise<WorkOrder> {
  return request<WorkOrder>(`${base(orgSlug)}/${workOrderId}/`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export function deleteWorkOrder(orgSlug: string, workOrderId: string): Promise<void> {
  return request<void>(`${base(orgSlug)}/${workOrderId}/`, { method: "DELETE" });
}

export function setWorkOrderStatus(
  orgSlug: string,
  workOrderId: string,
  status: WorkOrderStatus,
  reason = "",
): Promise<WorkOrder> {
  return request<WorkOrder>(`${base(orgSlug)}/${workOrderId}/status/`, {
    method: "POST",
    body: JSON.stringify({ status, reason }),
  });
}

/**
 * CONVERT TO WORK ORDER, from New Work Order's form filled in from the request
 * (2026-12-04): answers with the new work order. The customer is the request's.
 */
export function convertRequest(
  orgSlug: string,
  requestId: string,
  input: WorkOrderInput,
): Promise<WorkOrder> {
  return request<WorkOrder>(
    `${servicesApiPrefix(orgSlug)}/requests/${requestId}/convert/`,
    { method: "POST", body: JSON.stringify(input) },
  );
}

function choices<T>(
  orgSlug: string,
  kind: string,
  search: string,
  customerId: string | null = null,
  territory: string | null = null,
): Promise<T[]> {
  const query = new URLSearchParams({
    search,
    ...(customerId ? { customer_id: customerId } : {}),
    // R3: only items that fit the record's territory.
    ...(territory ? { territory } : {}),
  });
  return request<T[]>(`${base(orgSlug)}/choices/${kind}/?${query.toString()}`);
}

/** CUSTOMER FIRST (2026-12-03): only that customer's machines. */
export const fetchWorkOrderAssetChoices = (
  orgSlug: string,
  search: string,
  customerId: string | null = null,
) => choices<RequestAssetChoice>(orgSlug, "asset", search, customerId);
export const fetchWorkOrderCustomerChoices = (orgSlug: string, search: string) =>
  choices<CustomerChoice>(orgSlug, "customer", search);
export const fetchWorkOrderContactChoices = (orgSlug: string, search: string) =>
  choices<ContactChoice>(orgSlug, "contact", search);
export const fetchWorkOrderItemChoices = (
  orgSlug: string,
  search: string,
  territory: string | null = null,
) => choices<ProductPreset>(orgSlug, "item", search, null, territory);
