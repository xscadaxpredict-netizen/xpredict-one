import type { PurchaseOrderStatus, VendorStatus } from "../api/types";

export { longDate, money, rupees } from "../../sales/components/salesWords";

export const VENDOR_STATUS_LABEL: Record<VendorStatus, string> = {
  ACTIVE: "Active",
  INACTIVE: "Inactive",
};

export const PO_STATUS_LABEL: Record<PurchaseOrderStatus, string> = {
  DRAFT: "Draft",
  SENT: "Sent",
  CANCELLED: "Cancelled",
};

/** Nothing is said while nothing has arrived: Sent already says it. */
export const RECEIVE_STATUS_LABEL: Record<string, string> = {
  PARTIALLY_RECEIVED: "Partially received",
  RECEIVED: "Received",
};

export const GST_TREATMENT_OPTIONS = [
  { value: "", label: "Select GST treatment" },
  { value: "REGISTERED", label: "Registered Business — Regular" },
  { value: "COMPOSITION", label: "Registered Business — Composition" },
  { value: "UNREGISTERED", label: "Unregistered Business" },
  { value: "OVERSEAS", label: "Overseas" },
  { value: "SEZ", label: "Special Economic Zone (SEZ)" },
] as const;

export const PAYMENT_TERMS_OPTIONS = [
  { value: "", label: "Select payment terms" },
  { value: "DUE_ON_RECEIPT", label: "Due on Receipt" },
  { value: "NET_15", label: "Net 15" },
  { value: "NET_30", label: "Net 30" },
  { value: "NET_45", label: "Net 45" },
  { value: "NET_60", label: "Net 60" },
  { value: "ADVANCE", label: "Advance" },
] as const;

export const PAYMENT_TERMS_LABEL: Record<string, string> = {
  DUE_ON_RECEIPT: "Due on Receipt",
  NET_15: "Net 15",
  NET_30: "Net 30",
  NET_45: "Net 45",
  NET_60: "Net 60",
  ADVANCE: "Advance",
};
