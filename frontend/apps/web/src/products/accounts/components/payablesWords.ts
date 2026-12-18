import type {
  ExpenseCategory,
  ExpenseStatus,
  PaidThrough,
  PaymentMadeStatus,
} from "../api/types";

/** Payments Made and Expenses (the owner, 2026-12-15): Recorded, or Void. */
export const PAYMENT_MADE_STATUS_LABEL: Record<PaymentMadeStatus, string> = {
  RECORDED: "Recorded",
  VOID: "Void",
};

export const EXPENSE_STATUS_LABEL: Record<ExpenseStatus, string> = {
  RECORDED: "Recorded",
  VOID: "Void",
};

/** Where the money went out from. */
export const PAID_THROUGH_LABEL: Record<PaidThrough, string> = {
  BANK: "Bank account",
  CASH: "Cash in hand",
};

/** The expense heads -- a Chart of Accounts replaces these later. */
export const EXPENSE_CATEGORY_LABEL: Record<ExpenseCategory, string> = {
  TRAVEL: "Travel",
  FUEL: "Fuel & conveyance",
  FREIGHT: "Freight & courier",
  INSTALLATION: "Installation & site expenses",
  REPAIRS: "Repairs & maintenance",
  RENT: "Rent",
  UTILITIES: "Electricity & water",
  TELEPHONE: "Telephone & internet",
  OFFICE: "Office supplies & printing",
  PROFESSIONAL: "Professional fees",
  SALARIES: "Salaries & wages",
  MEALS: "Meals & refreshments",
  BANK_CHARGES: "Bank charges",
  OTHER: "Other",
};

export const GST_RATES = ["0", "5", "12", "18", "28"] as const;

/** Today, in the browser's own timezone, as YYYY-MM-DD. */
export function today(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}
