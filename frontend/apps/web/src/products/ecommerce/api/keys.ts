export const ecommerceKeys = {
  all: () => ["ecommerce"] as const,
  catalog: () => [...ecommerceKeys.all(), "catalog"] as const,
  myOrders: () => [...ecommerceKeys.all(), "my-orders"] as const,
};
