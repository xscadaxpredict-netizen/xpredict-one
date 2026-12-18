/**
 * The words of Services -> Requests (2026-12-01), in one place for the list,
 * the panel and the form.
 */

import type {
  PreferredTime,
  RaisedVia,
  RequestPriority,
  RequestStatus,
  RequestType,
} from "./api/requests";

export const REQUEST_STATUS_LABEL: Record<RequestStatus, string> = {
  NEW: "New",
  IN_PROGRESS: "In Progress",
  COMPLETED: "Completed",
  CANCELLED: "Cancelled",
};

export const REQUEST_TYPE_LABEL: Record<RequestType, string> = {
  BREAKDOWN: "Breakdown",
  INSTALLATION: "Installation",
  GENERAL_SERVICE: "General service",
  OTHER: "Other",
};

export const PRIORITY_LABEL: Record<RequestPriority, string> = {
  LOW: "Low",
  MEDIUM: "Medium",
  HIGH: "High",
  CRITICAL: "Critical",
};

export const RAISED_VIA_LABEL: Record<RaisedVia, string> = {
  PHONE: "Phone",
  WHATSAPP: "WhatsApp",
  EMAIL: "Email",
  SITE_VISIT: "Site visit",
  OTHER: "Other",
};

export const PREFERRED_TIME_LABEL: Record<PreferredTime, string> = {
  ANY: "Any time",
  MORNING: "Morning",
  AFTERNOON: "Afternoon",
  EVENING: "Evening",
};

/**
 * The moves a person makes (`REQUEST_MOVES`), as the menu offers them -- for a
 * request with no work order. NO "Start work" (the owner, 2026-12-04): a request
 * starts when it is converted to a work order. "Mark completed" straight from
 * New is for one solved without a visit; Reopen takes it back to New.
 */
export const REQUEST_MOVES: Record<RequestStatus, { to: RequestStatus; label: string }[]> = {
  NEW: [
    { to: "COMPLETED", label: "Mark completed" },
    { to: "CANCELLED", label: "Cancel request" },
  ],
  IN_PROGRESS: [
    { to: "COMPLETED", label: "Mark completed" },
    { to: "CANCELLED", label: "Cancel request" },
  ],
  COMPLETED: [{ to: "NEW", label: "Reopen" }],
  CANCELLED: [{ to: "NEW", label: "Restore" }],
};

export const isOpen = (status: RequestStatus) => status === "NEW" || status === "IN_PROGRESS";
