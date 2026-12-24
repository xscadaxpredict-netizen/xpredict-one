/** React Query keys for MIS (2026-12-21). One root, so one invalidate clears the app. */
export const misKeys = {
  all: () => ["mis"] as const,
  dashboard: () => ["mis", "dashboard"] as const,
};
