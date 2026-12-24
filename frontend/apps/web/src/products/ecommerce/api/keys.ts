export const ecommerceKeys = {
  all: () => ["ecommerce"] as const,
  dashboard: (from = "", to = "") => [...ecommerceKeys.all(), "dashboard", from, to] as const,
  catalog: () => [...ecommerceKeys.all(), "catalog"] as const,
  myOrders: () => [...ecommerceKeys.all(), "my-orders"] as const,
};
