export const accountsKeys = {
  all: () => ["accounts"] as const,
  salesOrders: () => [...accountsKeys.all(), "sales-orders"] as const,
  invoices: () => [...accountsKeys.all(), "invoices"] as const,
  payments: () => [...accountsKeys.all(), "payments"] as const,
  commissions: () => [...accountsKeys.all(), "commissions"] as const,
  bankAccounts: () => [...accountsKeys.all(), "bank-accounts"] as const,
  salesReturns: () => [...accountsKeys.all(), "sales-returns"] as const,
  creditNotes: () => [...accountsKeys.all(), "credit-notes"] as const,
  bills: () => [...accountsKeys.all(), "bills"] as const,
  billChoices: (poId: string, vendorId: string) =>
    [...accountsKeys.all(), "bill-choices", poId, vendorId] as const,
  /** Under bills(), so anything that refreshes bills refreshes the planner. */
  planner: () => [...accountsKeys.bills(), "planner"] as const,
  paymentsMade: () => [...accountsKeys.all(), "payments-made"] as const,
  openBills: (vendorId: string, billId: string) =>
    [...accountsKeys.all(), "open-bills", vendorId, billId] as const,
  dashboard: (from: string, to: string, customer: string, vendor: string) =>
    [...accountsKeys.all(), "dashboard", from, to, customer, vendor] as const,
  statement: (customer: string, from: string, to: string) =>
    [...accountsKeys.all(), "statement", customer, from, to] as const,
};
