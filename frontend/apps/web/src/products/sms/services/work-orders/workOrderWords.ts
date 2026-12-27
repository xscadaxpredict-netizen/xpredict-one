/**
 * The words and paths of Services -> Work Orders (2026-12-02), in one place
 * for the list, the panel and the form. Type, priority and preferred time are
 * a request's lists (`requestWords`).
 *
 *   new:  /<org>/sms/services/work-orders/new?back=…
 *   edit: /<org>/sms/services/work-orders/<workOrderId>/edit?back=…
 */

import type { WorkOrderStatus } from "./api/workOrders";
import { servicesUiPrefix } from "../../../../shared/appContext";

export const WORK_ORDER_STATUS_LABEL: Record<WorkOrderStatus, string> = {
  NEW: "New",
  IN_PROGRESS: "In Progress",
  COMPLETED: "Completed",
  CANCELLED: "Cancelled",
};

/**
 * The moves a person makes (`WORK_ORDER_MOVES`), as the menu offers them. NO
 * "Start work" (the owner, 2026-12-03): a work order starts when its first
 * appointment starts. "Mark completed" on a New one is for a work order with no
 * services (the screen greys it otherwise; the server refuses it too).
 */
export const WORK_ORDER_MOVES: Record<WorkOrderStatus, { to: WorkOrderStatus; label: string }[]> =
  {
    NEW: [
      { to: "COMPLETED", label: "Mark completed" },
      { to: "CANCELLED", label: "Cancel work order" },
    ],
    IN_PROGRESS: [
      { to: "COMPLETED", label: "Mark completed" },
      { to: "CANCELLED", label: "Cancel work order" },
    ],
    COMPLETED: [{ to: "IN_PROGRESS", label: "Reopen" }],
    CANCELLED: [{ to: "NEW", label: "Restore" }],
  };

/** Why a technician's ⋮ is greyed on the work order of their visit (2026-12-26). */
export const WORK_ORDER_BY_VISIT =
  "You see this work order because of a visit. You cannot change it.";

export const isOpenWorkOrder = (status: WorkOrderStatus) =>
  status === "NEW" || status === "IN_PROGRESS";

export function workOrdersPath(orgSlug: string): string {
  return `${servicesUiPrefix(orgSlug)}/services/work-orders`;
}

export function workOrderFormPath({
  orgSlug,
  workOrderId,
  requestId,
  back,
}: {
  orgSlug: string;
  workOrderId?: string;
  /** CONVERT TO WORK ORDER (2026-12-04): New Work Order filled in from this request. */
  requestId?: string;
  back: string;
}): string {
  const base = workOrdersPath(orgSlug);
  const params = new URLSearchParams({ back });
  if (!workOrderId && requestId) params.set("request", requestId);
  return `${workOrderId ? `${base}/${workOrderId}/edit` : `${base}/new`}?${params.toString()}`;
}

/** `back` if it is a page of this organisation's DMS, else the Work Orders list. */
export function workOrderBack(value: string | null, orgSlug: string): string {
  const fallback = workOrdersPath(orgSlug);
  const prefix = `${servicesUiPrefix(orgSlug)}/`;
  if (!value || !value.startsWith(prefix) || value.startsWith("//")) return fallback;
  return value;
}
