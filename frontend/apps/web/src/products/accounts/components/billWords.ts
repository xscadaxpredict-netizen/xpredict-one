import type { BillStatus } from "../api/types";

/** A bill's statuses (the owner, 2026-12-15): Open, Partially paid, Paid, Void. */
export const BILL_STATUS_LABEL: Record<BillStatus, string> = {
  OPEN: "Open",
  PARTIALLY_PAID: "Partially paid",
  PAID: "Paid",
  VOID: "Void",
};
