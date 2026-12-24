/** React Query keys for Administration (2026-12-21). One root, so one invalidate clears the app. */
export const administrationKeys = {
  all: () => ["administration"] as const,
  dashboard: () => ["administration", "dashboard"] as const,
};
