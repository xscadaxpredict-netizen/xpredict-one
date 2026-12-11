export const inventoryKeys = {
  all: () => ["inventory"] as const,
  items: () => [...inventoryKeys.all(), "items"] as const,
  packages: () => [...inventoryKeys.all(), "packages"] as const,
};
