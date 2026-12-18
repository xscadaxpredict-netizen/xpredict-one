/**
 * The words and paths of Services -> Service Appointments (2026-12-03), in one
 * place for the list, the panel and the form.
 *
 *   new:  /<org>/sms/services/appointments/new?back=…[&work_order=<id>]
 *   edit: /<org>/sms/services/appointments/<appointmentId>/edit?back=…
 */

import type { Appointment, AppointmentStatus } from "./api/appointments";
import { servicesUiPrefix } from "../../../../shared/appContext";

export const APPOINTMENT_STATUS_LABEL: Record<AppointmentStatus, string> = {
  SCHEDULED: "Scheduled",
  IN_PROGRESS: "In Progress",
  COMPLETED: "Completed",
  CANCELLED: "Cancelled",
};

/**
 * The moves the server allows BY HAND (`APPOINTMENT_MOVES`), as the menu offers
 * them. NO "Mark completed" and NO "Reopen" (the owner, 2026-12-08): a visit is
 * completed by SIGNING ITS SERVICE REPORT and taken back by REOPENING it --
 * the menu offers "Write service report" / "Open service report" instead.
 */
export const APPOINTMENT_MOVES: Record<
  AppointmentStatus,
  { to: AppointmentStatus; label: string }[]
> = {
  SCHEDULED: [
    { to: "IN_PROGRESS", label: "Start visit" },
    { to: "CANCELLED", label: "Cancel appointment" },
  ],
  IN_PROGRESS: [{ to: "CANCELLED", label: "Cancel appointment" }],
  COMPLETED: [],
  CANCELLED: [{ to: "SCHEDULED", label: "Restore" }],
};

export const isOpenAppointment = (status: AppointmentStatus) =>
  status === "SCHEDULED" || status === "IN_PROGRESS";

/** "09:00–11:00". */
export const timeRange = (a: Pick<Appointment, "start_time" | "end_time">) =>
  `${a.start_time}–${a.end_time}`;

export function appointmentsPath(orgSlug: string): string {
  return `${servicesUiPrefix(orgSlug)}/services/appointments`;
}

export function appointmentFormPath({
  orgSlug,
  appointmentId,
  workOrderId,
  back,
}: {
  orgSlug: string;
  appointmentId?: string;
  /** A new one for this work order (its panel's "Schedule appointment"). */
  workOrderId?: string;
  back: string;
}): string {
  const base = appointmentsPath(orgSlug);
  const params = new URLSearchParams({ back });
  if (!appointmentId && workOrderId) params.set("work_order", workOrderId);
  return `${appointmentId ? `${base}/${appointmentId}/edit` : `${base}/new`}?${params.toString()}`;
}

/** `back` if it is a page of this organisation's DMS, else the appointments list. */
export function appointmentBack(value: string | null, orgSlug: string): string {
  const fallback = appointmentsPath(orgSlug);
  const prefix = `${servicesUiPrefix(orgSlug)}/`;
  if (!value || !value.startsWith(prefix) || value.startsWith("//")) return fallback;
  return value;
}
