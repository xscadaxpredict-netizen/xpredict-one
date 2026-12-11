export const accountsKeys = {
  all: () => ["accounts"] as const,
  salesOrders: () => [...accountsKeys.all(), "sales-orders"] as const,
  invoices: () => [...accountsKeys.all(), "invoices"] as const,
  payments: () => [...accountsKeys.all(), "payments"] as const,
  commissions: () => [...accountsKeys.all(), "commissions"] as const,
  bankAccounts: () => [...accountsKeys.all(), "bank-accounts"] as const,
};
