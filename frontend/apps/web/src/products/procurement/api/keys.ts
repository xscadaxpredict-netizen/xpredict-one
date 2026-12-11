export const procurementKeys = {
  all: () => ["procurement"] as const,
  orders: () => [...procurementKeys.all(), "orders"] as const,
  vendors: () => [...procurementKeys.all(), "vendors"] as const,
};
