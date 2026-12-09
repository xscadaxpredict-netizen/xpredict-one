export const purchaseKeys = {
  all: () => ["dms", "purchase"] as const,
  vendors: () => ["dms", "purchase", "vendors"] as const,
  vendor: (id: string) => ["dms", "purchase", "vendors", id] as const,
  orders: () => ["dms", "purchase", "orders"] as const,
  order: (id: string) => ["dms", "purchase", "orders", id] as const,
};
