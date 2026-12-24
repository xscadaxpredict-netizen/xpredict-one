import type {
  PaidThrough,
  PaymentMadeStatus,
} from "../api/types";

/** Payments Made (the owner, 2026-12-15): Recorded, or Void. */
export const PAYMENT_MADE_STATUS_LABEL: Record<PaymentMadeStatus, string> = {
  RECORDED: "Recorded",
  VOID: "Void",
};

/** Where the money went out from. */
export const PAID_THROUGH_LABEL: Record<PaidThrough, string> = {
  BANK: "Bank account",
  CASH: "Cash in hand",
};

/** Today, in the browser's own timezone, as YYYY-MM-DD. */
export function today(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}
