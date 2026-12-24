/**
 * Server state for Services -> Service Reports. Signing a report completes its
 * appointment (and maybe its work order and request); reopening takes them
 * back -- so every write refreshes those lists too.
 */

import { keepPreviousData } from "@tanstack/react-query";
import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { appointmentKeys } from "../../appointments/hooks/useAppointments";
import { requestKeys } from "../../requests/hooks/useRequests";
import { workOrderKeys } from "../../work-orders/hooks/useWorkOrders";
import {
  addReportPhoto,
  createServiceReport,
  deleteReportPhoto,
  fetchReportItemChoices,
  fetchServiceReports,
  makeSignLink,
  reopenServiceReport,
  signServiceReport,
  updateServiceReport,
  type ReportInput,
} from "../api/serviceReports";

export const serviceReportKeys = {
  list: () => ["dms", "service-reports", "list"] as const,
  items: (search: string) => ["dms", "service-reports", "choices", "item", search] as const,
};

const AFTER_A_WRITE = [
  serviceReportKeys.list(),
  appointmentKeys.list(),
  workOrderKeys.list(),
  requestKeys.list(),
];

export function useServiceReports({ enabled = true }: { enabled?: boolean } = {}) {
  return useOrgQuery({
    key: serviceReportKeys.list(),
    queryFn: (orgSlug) => fetchServiceReports(orgSlug),
    enabled,
  });
}

export function useReportItemChoices(search: string, territory?: string | null) {
  return useOrgQuery({
    key: [...serviceReportKeys.items(search.trim()), territory ?? "all"] as const,
    queryFn: (orgSlug) => fetchReportItemChoices(orgSlug, search.trim(), territory),
    placeholderData: keepPreviousData,
  });
}

export function useCreateServiceReport() {
  return useOrgMutation({
    mutationFn: (orgSlug, appointmentId: string) => createServiceReport(orgSlug, appointmentId),
    invalidates: AFTER_A_WRITE,
  });
}

export function useUpdateServiceReport() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { reportId: string; input: Partial<ReportInput> }) =>
      updateServiceReport(orgSlug, variables.reportId, variables.input),
    invalidates: AFTER_A_WRITE,
  });
}

export function useAddReportPhoto() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { reportId: string; file: File; caption: string }) =>
      addReportPhoto(orgSlug, variables.reportId, variables.file, variables.caption),
    invalidates: AFTER_A_WRITE,
  });
}

export function useDeleteReportPhoto() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { reportId: string; photoId: string }) =>
      deleteReportPhoto(orgSlug, variables.reportId, variables.photoId),
    invalidates: AFTER_A_WRITE,
  });
}

export function useSignServiceReport() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: {
        reportId: string;
        signer: "technician" | "customer";
        signature: string;
        customer_name?: string;
      },
    ) => {
      const { reportId, ...body } = variables;
      return signServiceReport(orgSlug, reportId, body);
    },
    invalidates: AFTER_A_WRITE,
  });
}

export function useMakeSignLink() {
  return useOrgMutation({
    mutationFn: (orgSlug, reportId: string) => makeSignLink(orgSlug, reportId),
    invalidates: AFTER_A_WRITE,
  });
}

export function useReopenServiceReport() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { reportId: string; reason: string }) =>
      reopenServiceReport(orgSlug, variables.reportId, variables.reason),
    invalidates: AFTER_A_WRITE,
  });
}
