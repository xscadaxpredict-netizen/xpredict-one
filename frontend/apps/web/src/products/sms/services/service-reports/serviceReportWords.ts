/**
 * The words and paths of Services -> Service Reports (2026-12-08), in one place
 * for the list, the panel, the form and the appointment's screens.
 *
 *   list: /<org>/sms/services/service-reports
 *   one:  /<org>/sms/services/service-reports/<reportId>
 *   edit: /<org>/sms/services/service-reports/<reportId>/edit?back=…
 */

import type { ReportStatus, ServiceReport } from "./api/serviceReports";
import { servicesUiPrefix } from "../../../../shared/appContext";

export const REPORT_STATUS_LABEL: Record<ReportStatus, string> = {
  DRAFT: "Draft",
  SIGNED: "Signed",
};

/** Where a report stands, in one line: what is still missing before it is signed. */
export function signatureStep(report: Pick<ServiceReport, "status" | "technician_signature">): string {
  if (report.status === "SIGNED") return "Signed by both";
  return report.technician_signature ? "Waiting for the customer" : "Waiting for the technician";
}

export function serviceReportsPath(orgSlug: string): string {
  return `${servicesUiPrefix(orgSlug)}/services/service-reports`;
}

export function serviceReportFormPath({
  orgSlug,
  reportId,
  back,
}: {
  orgSlug: string;
  reportId: string;
  back: string;
}): string {
  const params = new URLSearchParams({ back });
  return `${serviceReportsPath(orgSlug)}/${reportId}/edit?${params.toString()}`;
}

/** `back` if it is a page of this organisation's DMS, else the report itself. */
/** View PDF: the preview of exactly what Download PDF gives, with its own Download. */
export function serviceReportPdfPath({
  orgSlug,
  reportId,
  back,
}: {
  orgSlug: string;
  reportId: string;
  back: string;
}): string {
  const params = new URLSearchParams({ back });
  return `${serviceReportsPath(orgSlug)}/${reportId}/pdf?${params.toString()}`;
}

/** The file name a downloaded report gets: its number, slashes made dashes. */
export function reportPdfName(srNo: string): string {
  return `${srNo.replaceAll("/", "-")}.pdf`;
}

export function serviceReportBack(value: string | null, orgSlug: string, reportId: string): string {
  const fallback = `${serviceReportsPath(orgSlug)}/${reportId}`;
  const prefix = `${servicesUiPrefix(orgSlug)}/`;
  if (!value || !value.startsWith(prefix) || value.startsWith("//")) return fallback;
  return value;
}
