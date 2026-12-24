export const smsKeys = {
  all: ["sms"] as const,
  assets: (orgSlug: string) => [...smsKeys.all, "assets", orgSlug] as const,
  requests: (orgSlug: string) => [...smsKeys.all, "requests", orgSlug] as const,
  workOrders: (orgSlug: string) => [...smsKeys.all, "work-orders", orgSlug] as const,
  appointments: (orgSlug: string) => [...smsKeys.all, "appointments", orgSlug] as const,
  serviceReports: (orgSlug: string) => [...smsKeys.all, "service-reports", orgSlug] as const,
  amcPlans: (orgSlug: string) => [...smsKeys.all, "amc-plans", orgSlug] as const,
  maintenanceSchedules: (orgSlug: string) =>
    [...smsKeys.all, "maintenance-schedules", orgSlug] as const,
};
