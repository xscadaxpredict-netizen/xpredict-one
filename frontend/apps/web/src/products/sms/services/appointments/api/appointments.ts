/**
 * SERVICES -> SERVICE APPOINTMENTS (the owner, 2026-12-03): one visit by one
 * technician, on a date between two times, doing some or all of one work
 * order's SERVICE lines.
 *
 *   GET    site-services/appointments/                   the list, by date and time (service_appointment.view)
 *   POST   site-services/appointments/                   a new one (service_appointment.create)
 *   GET    site-services/appointments/<id>/              one appointment
 *   PATCH  site-services/appointments/<id>/              Edit (service_appointment.update), open ones only
 *   DELETE site-services/appointments/<id>/              Delete (service_appointment.delete), Scheduled only
 *   POST   site-services/appointments/<id>/status/       move it along: Cancel is .cancel, every other move .update
 *   GET    site-services/appointments/choices/work_order/   open work orders (`search`; `id` for one)
 *   GET    site-services/appointments/choices/technician/   who may go (`work_order_id` | `appointment_id`)
 *   GET    site-services/appointments/choices/service/      the work order's services, with what holds each
 */

import { request } from "../../../../../shared/api/request";
import { servicesApiPrefix } from "../../../../../shared/appContext";
import type { Address } from "../../../../dms/sales/api/types";
import type { Named } from "../../assets/api/assets";
import type { RequestAssetSummary } from "../../requests/api/requests";
import type { WorkOrderStatus } from "../../work-orders/api/workOrders";

export type AppointmentStatus = "SCHEDULED" | "IN_PROGRESS" | "COMPLETED" | "CANCELLED";

export interface AppointmentHistoryEntry {
  at: string;
  by: string;
  by_name: string;
  to: AppointmentStatus;
  from?: AppointmentStatus;
  reason?: string;
}

/** One of the work order's service lines the appointment does. */
export interface AppointmentService {
  id: string;
  item_name: string;
  description: string;
  quantity: number;
  unit: string;
}

export interface Appointment {
  owner?: { id: string; name: string } | null;
  id: string;
  sa_no: string;
  /** `in_sight`: the person may open it (a cancelled visit's technician may not). */
  work_order: {
    id: string;
    wo_no: string;
    summary: string;
    status: WorkOrderStatus;
    in_sight: boolean;
  };
  customer: Named;
  assets: RequestAssetSummary[];
  address: Address;
  /** `YYYY-MM-DD`. */
  scheduled_date: string;
  /** `HH:MM`. */
  start_time: string;
  end_time: string;
  /** Null: UNASSIGNED (the owner, 2026-12-07) -- somebody is assigned later. */
  technician: Named | null;
  notes: string;
  services: AppointmentService[];
  status: AppointmentStatus;
  is_overdue: boolean;
  started_at: string | null;
  completed_at: string | null;
  cancelled_at: string | null;
  cancel_reason: string;
  history: AppointmentHistoryEntry[];
  /**
   * ITS SERVICE REPORT, once written (2026-12-08). A visit is COMPLETED by
   * signing it, and taken back by reopening it -- never by hand.
   */
  report: { id: string; sr_no: string; status: "DRAFT" | "SIGNED" } | null;
  territory_id: string;
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

/** What New / Edit Appointment sends. `line_ids` replaces its services. */
export interface AppointmentInput {
  owner_user_id?: string | null;
  /** Null leaves it unassigned (or unassigns a Scheduled one). */
  technician_user_id: string | null;
  line_ids: string[];
  scheduled_date: string;
  start_time: string;
  end_time: string;
  notes: string;
}

/** An open work order the form offers. */
export interface AppointmentWorkOrderChoice {
  id: string;
  wo_no: string;
  summary: string;
  status: WorkOrderStatus;
  customer: Named;
}

/** Somebody who may go: SMS at the work order's territory or under it. */
export interface TechnicianChoice {
  user_id: string;
  name: string;
  email: string;
}

/** One of the work order's services, with the appointment holding it (null: free). */
export interface ServiceChoice extends AppointmentService {
  booked_on: { id: string; sa_no: string; status: AppointmentStatus } | null;
}

const base = (orgSlug: string) => `${servicesApiPrefix(orgSlug)}/appointments`;

export function fetchAppointments(orgSlug: string): Promise<Appointment[]> {
  return request<Appointment[]>(`${base(orgSlug)}/`);
}

export function createAppointment(
  orgSlug: string,
  input: AppointmentInput & { work_order_id: string },
): Promise<Appointment> {
  return request<Appointment>(`${base(orgSlug)}/`, { method: "POST", body: JSON.stringify(input) });
}

export function updateAppointment(
  orgSlug: string,
  appointmentId: string,
  input: Partial<AppointmentInput>,
): Promise<Appointment> {
  return request<Appointment>(`${base(orgSlug)}/${appointmentId}/`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export function deleteAppointment(orgSlug: string, appointmentId: string): Promise<void> {
  return request<void>(`${base(orgSlug)}/${appointmentId}/`, { method: "DELETE" });
}

export function setAppointmentStatus(
  orgSlug: string,
  appointmentId: string,
  status: AppointmentStatus,
  reason = "",
): Promise<Appointment> {
  return request<Appointment>(`${base(orgSlug)}/${appointmentId}/status/`, {
    method: "POST",
    body: JSON.stringify({ status, reason }),
  });
}

/** Which work order the technician and service pickers are about. */
export interface ForWorkOrder {
  workOrderId: string | null;
  /** When editing: the appointment's own services count as free. */
  appointmentId: string | null;
}

function about({ workOrderId, appointmentId }: ForWorkOrder): string {
  const query = new URLSearchParams(
    appointmentId ? { appointment_id: appointmentId } : { work_order_id: workOrderId ?? "" },
  );
  return query.toString();
}

export function fetchAppointmentWorkOrders(
  orgSlug: string,
  search: string,
): Promise<AppointmentWorkOrderChoice[]> {
  const query = new URLSearchParams({ search });
  return request<AppointmentWorkOrderChoice[]>(
    `${base(orgSlug)}/choices/work_order/?${query.toString()}`,
  );
}

/** One open work order by its id (empty if closed or not the person's to see). */
export function fetchAppointmentWorkOrder(
  orgSlug: string,
  workOrderId: string,
): Promise<AppointmentWorkOrderChoice[]> {
  const query = new URLSearchParams({ id: workOrderId });
  return request<AppointmentWorkOrderChoice[]>(
    `${base(orgSlug)}/choices/work_order/?${query.toString()}`,
  );
}

export function fetchAppointmentTechnicians(
  orgSlug: string,
  target: ForWorkOrder,
): Promise<TechnicianChoice[]> {
  return request<TechnicianChoice[]>(`${base(orgSlug)}/choices/technician/?${about(target)}`);
}

export function fetchAppointmentServices(
  orgSlug: string,
  target: ForWorkOrder,
): Promise<ServiceChoice[]> {
  return request<ServiceChoice[]>(`${base(orgSlug)}/choices/service/?${about(target)}`);
}
