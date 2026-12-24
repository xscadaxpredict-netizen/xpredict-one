export const inventoryKeys = {
  all: () => ["inventory"] as const,
  stock: () => [...inventoryKeys.all(), "stock"] as const,
  itemStock: (itemId: string) => [...inventoryKeys.stock(), "item", itemId] as const,
  movements: (from: string, to: string) =>
    [...inventoryKeys.stock(), "movements", from, to] as const,
  ledger: (itemId: string, from: string, to: string) =>
    [...inventoryKeys.stock(), "ledger", itemId, from, to] as const,
  adjustments: () => [...inventoryKeys.all(), "adjustments"] as const,
  adjustment: (id: string) => [...inventoryKeys.adjustments(), id] as const,
  receivable: () => [...inventoryKeys.all(), "receivable"] as const,
  receives: () => [...inventoryKeys.all(), "receives"] as const,
  shipments: () => [...inventoryKeys.all(), "shipments"] as const,
  dashboard: () => [...inventoryKeys.all(), "dashboard"] as const,
  summary: (from: string, to: string) =>
    [...inventoryKeys.all(), "reports", "summary", from, to] as const,
  reasons: () => [...inventoryKeys.all(), "reasons"] as const,
};
