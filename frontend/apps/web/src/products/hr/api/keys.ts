/** React Query keys for HR (2026-12-21). One root, so one invalidate clears the app. */
export const hrKeys = {
  all: () => ["hr"] as const,
  dashboard: () => ["hr", "dashboard"] as const,
};
