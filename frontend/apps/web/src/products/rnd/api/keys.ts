/** React Query keys for Research & Development (2026-12-21). One root, so one invalidate clears the app. */
export const rndKeys = {
  all: () => ["rnd"] as const,
  dashboard: () => ["rnd", "dashboard"] as const,
};
