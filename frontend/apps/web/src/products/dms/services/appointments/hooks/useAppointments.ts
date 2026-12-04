/**
 * Server state for Services -> Service Appointments. Starting an appointment
 * may move its work order (and that work order's request), so every write
 * refreshes those lists too.
 */

import { keepPreviousData } from "@tanstack/react-query";
import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { requestKeys } from "../../requests/hooks/useRequests";
import { workOrderKeys } from "../../work-orders/hooks/useWorkOrders";
import {
  createAppointment,
  deleteAppointment,
  fetchAppointmentServices,
  fetchAppointmentTechnicians,
  fetchAppointmentWorkOrder,
  fetchAppointmentWorkOrders,
  fetchAppointments,
  setAppointmentStatus,
  updateAppointment,
  type AppointmentInput,
  type AppointmentStatus,
  type ForWorkOrder,
} from "../api/appointments";

export const appointmentKeys = {
  list: () => ["dms", "appointments", "list"] as const,
  choices: (kind: string, ...more: (string | null)[]) =>
    ["dms", "appointments", "choices", kind, ...more] as const,
};

const AFTER_A_WRITE = [
  appointmentKeys.list(),
  ["dms", "appointments", "choices"] as const,
  workOrderKeys.list(),
  requestKeys.list(),
];

/** `enabled: false` for somebody who may not see appointments (a work order's panel). */
export function useAppointments({ enabled = true }: { enabled?: boolean } = {}) {
  return useOrgQuery({
    key: appointmentKeys.list(),
    queryFn: (orgSlug) => fetchAppointments(orgSlug),
    enabled,
  });
}

export function useAppointmentWorkOrders(search: string) {
  return useOrgQuery({
    key: appointmentKeys.choices("work_order", search.trim()),
    queryFn: (orgSlug) => fetchAppointmentWorkOrders(orgSlug, search.trim()),
    placeholderData: keepPreviousData,
  });
}

/** The work order "Schedule appointment" came with (off without one). */
export function useAppointmentWorkOrder(workOrderId: string | null) {
  return useOrgQuery({
    key: appointmentKeys.choices("work_order_id", workOrderId),
    queryFn: (orgSlug) => fetchAppointmentWorkOrder(orgSlug, workOrderId ?? ""),
    enabled: Boolean(workOrderId),
  });
}

/** Who may go for the work order (off until one is picked). */
export function useAppointmentTechnicians(target: ForWorkOrder) {
  return useOrgQuery({
    key: appointmentKeys.choices("technician", target.workOrderId, target.appointmentId),
    queryFn: (orgSlug) => fetchAppointmentTechnicians(orgSlug, target),
    enabled: Boolean(target.workOrderId || target.appointmentId),
  });
}

/** The work order's services, with what holds each (off until one is picked). */
export function useAppointmentServices(target: ForWorkOrder) {
  return useOrgQuery({
    key: appointmentKeys.choices("service", target.workOrderId, target.appointmentId),
    queryFn: (orgSlug) => fetchAppointmentServices(orgSlug, target),
    enabled: Boolean(target.workOrderId || target.appointmentId),
  });
}

export function useCreateAppointment() {
  return useOrgMutation({
    mutationFn: (orgSlug, input: AppointmentInput & { work_order_id: string }) =>
      createAppointment(orgSlug, input),
    invalidates: AFTER_A_WRITE,
  });
}

export function useUpdateAppointment() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { appointmentId: string; input: Partial<AppointmentInput> },
    ) => updateAppointment(orgSlug, variables.appointmentId, variables.input),
    invalidates: AFTER_A_WRITE,
  });
}

export function useDeleteAppointment() {
  return useOrgMutation({
    mutationFn: (orgSlug, appointmentId: string) => deleteAppointment(orgSlug, appointmentId),
    invalidates: AFTER_A_WRITE,
  });
}

export function useSetAppointmentStatus() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { appointmentId: string; status: AppointmentStatus; reason?: string },
    ) =>
      setAppointmentStatus(orgSlug, variables.appointmentId, variables.status, variables.reason),
    invalidates: AFTER_A_WRITE,
  });
}
