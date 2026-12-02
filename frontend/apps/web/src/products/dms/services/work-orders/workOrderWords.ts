/**
 * The words and paths of Services -> Work Orders (2026-12-02), in one place
 * for the list, the panel and the form. Type, priority and preferred time are
 * a request's lists (`requestWords`).
 *
 *   new:  /<org>/dms/services/work-orders/new?back=…
 *   edit: /<org>/dms/services/work-orders/<workOrderId>/edit?back=…
 */

import type { WorkOrderStatus } from "./api/workOrders";

export const WORK_ORDER_STATUS_LABEL: Record<WorkOrderStatus, string> = {
  NEW: "New",
  IN_PROGRESS: "In Progress",
  COMPLETED: "Completed",
  CANCELLED: "Cancelled",
};

/** The moves the server allows (`WORK_ORDER_MOVES`), as the menu offers them. */
export const WORK_ORDER_MOVES: Record<WorkOrderStatus, { to: WorkOrderStatus; label: string }[]> =
  {
    NEW: [
      { to: "IN_PROGRESS", label: "Start work" },
      { to: "CANCELLED", label: "Cancel work order" },
    ],
    IN_PROGRESS: [
      { to: "COMPLETED", label: "Mark completed" },
      { to: "CANCELLED", label: "Cancel work order" },
    ],
    COMPLETED: [{ to: "IN_PROGRESS", label: "Reopen" }],
    CANCELLED: [{ to: "NEW", label: "Restore" }],
  };

export const isOpenWorkOrder = (status: WorkOrderStatus) =>
  status === "NEW" || status === "IN_PROGRESS";

export function workOrdersPath(orgSlug: string): string {
  return `/${orgSlug}/dms/services/work-orders`;
}

export function workOrderFormPath({
  orgSlug,
  workOrderId,
  back,
}: {
  orgSlug: string;
  workOrderId?: string;
  back: string;
}): string {
  const base = workOrdersPath(orgSlug);
  const params = new URLSearchParams({ back });
  return `${workOrderId ? `${base}/${workOrderId}/edit` : `${base}/new`}?${params.toString()}`;
}

/** `back` if it is a page of this organisation's DMS, else the Work Orders list. */
export function workOrderBack(value: string | null, orgSlug: string): string {
  const fallback = workOrdersPath(orgSlug);
  if (!value || !value.startsWith(`/${orgSlug}/dms/`) || value.startsWith("//")) return fallback;
  return value;
}
