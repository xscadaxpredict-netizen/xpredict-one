/**
 * Server state for Services -> Scheduled Maintenance. A schedule is read on its
 * AMC plan's panel and on its asset's panel too, which ask the same list.
 */

import { keepPreviousData } from "@tanstack/react-query";
import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { appointmentKeys } from "../../appointments/hooks/useAppointments";
import { workOrderKeys } from "../../work-orders/hooks/useWorkOrders";
import {
  actOnMissedVisit,
  createMaintenanceSchedule,
  deleteMaintenanceSchedule,
  fetchMaintenanceAssetChoices,
  fetchMaintenanceCustomerChoices,
  fetchMaintenanceItemChoices,
  fetchMaintenancePlanChoices,
  fetchMaintenanceOwnerChoices,
  fetchMaintenanceSchedules,
  setMaintenanceScheduleStatus,
  updateMaintenanceSchedule,
  type MaintenanceScheduleInput,
  type MaintenanceScheduleStatus,
  type MissedVisitAction,
} from "../api/maintenanceSchedules";

export const maintenanceKeys = {
  list: () => ["dms", "maintenance-schedules", "list"] as const,
  choices: (kind: string, ...more: (string | null)[]) =>
    ["dms", "maintenance-schedules", "choices", kind, ...more] as const,
};

const AFTER_A_WRITE = [maintenanceKeys.list()];

/** Off for somebody who may not see Scheduled Maintenance (a plan's or asset's panel asks). */
export function useMaintenanceSchedules({ enabled = true }: { enabled?: boolean } = {}) {
  return useOrgQuery({
    key: maintenanceKeys.list(),
    queryFn: (orgSlug) => fetchMaintenanceSchedules(orgSlug),
    enabled,
  });
}

export function useMaintenanceCustomerChoices(search: string) {
  return useOrgQuery({
    key: maintenanceKeys.choices("customer", search.trim()),
    queryFn: (orgSlug) => fetchMaintenanceCustomerChoices(orgSlug, search.trim()),
    placeholderData: keepPreviousData,
  });
}

/** The picked customer's live plans; off until a customer is picked. */
export function useMaintenancePlanChoices(customerId: string | null) {
  return useOrgQuery({
    key: maintenanceKeys.choices("plan", customerId),
    queryFn: (orgSlug) => fetchMaintenancePlanChoices(orgSlug, customerId ?? ""),
    enabled: customerId !== null,
  });
}

/** The picked plan's assets; off until a plan is picked. */
export function useMaintenanceAssetChoices(planId: string | null) {
  return useOrgQuery({
    key: maintenanceKeys.choices("asset", planId),
    queryFn: (orgSlug) => fetchMaintenanceAssetChoices(orgSlug, planId ?? ""),
    enabled: planId !== null,
  });
}

/** Who may be responsible under the picked plan; off until a plan is picked. */
export function useMaintenanceOwnerChoices(planId: string | null) {
  return useOrgQuery({
    key: maintenanceKeys.choices("owner", planId),
    queryFn: (orgSlug) => fetchMaintenanceOwnerChoices(orgSlug, planId ?? ""),
    enabled: planId !== null,
  });
}

export function useMaintenanceItemChoices(territory?: string | null) {
  return useOrgQuery({
    key: [...maintenanceKeys.choices("item"), territory ?? "all"] as const,
    queryFn: (orgSlug) => fetchMaintenanceItemChoices(orgSlug, territory),
  });
}

export function useCreateMaintenanceSchedule() {
  return useOrgMutation({
    mutationFn: (orgSlug, input: MaintenanceScheduleInput) =>
      createMaintenanceSchedule(orgSlug, input),
    invalidates: AFTER_A_WRITE,
  });
}

export function useUpdateMaintenanceSchedule() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { scheduleId: string; input: Partial<MaintenanceScheduleInput> },
    ) => updateMaintenanceSchedule(orgSlug, variables.scheduleId, variables.input),
    invalidates: AFTER_A_WRITE,
  });
}

export function useDeleteMaintenanceSchedule() {
  return useOrgMutation({
    mutationFn: (orgSlug, scheduleId: string) => deleteMaintenanceSchedule(orgSlug, scheduleId),
    invalidates: AFTER_A_WRITE,
  });
}

/**
 * Make a missed visit now, skip it, or undo a skip (2026-12-08). Making one
 * adds a work order and an appointment, so their lists refresh too.
 */
export function useMaintenanceVisitAction() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { scheduleId: string } & MissedVisitAction) => {
      const { scheduleId, ...body } = variables;
      return actOnMissedVisit(orgSlug, scheduleId, body);
    },
    invalidates: [maintenanceKeys.list(), workOrderKeys.list(), appointmentKeys.list()],
  });
}

export function useSetMaintenanceScheduleStatus() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { scheduleId: string; status: MaintenanceScheduleStatus; reason?: string },
    ) =>
      setMaintenanceScheduleStatus(
        orgSlug,
        variables.scheduleId,
        variables.status,
        variables.reason,
      ),
    invalidates: AFTER_A_WRITE,
  });
}
