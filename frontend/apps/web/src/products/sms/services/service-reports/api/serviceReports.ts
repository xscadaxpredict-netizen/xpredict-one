/**
 * SERVICES -> SERVICE REPORTS (the owner, 2026-12-08; after Zoho FSM): the
 * signed record of ONE visit -- found, done, used -- signed by the technician
 * and the customer. One per service appointment, written while the visit is in
 * progress; the customer's signature locks it and COMPLETES the visit.
 *
 *   GET    site-services/appointment-reports/                 the list (view)
 *   POST   site-services/appointment-reports/                 write one {appointment_id} (create)
 *   GET    site-services/appointment-reports/<id>/            one report
 *   PATCH  site-services/appointment-reports/<id>/            edit a draft (update)
 *   POST   site-services/appointment-reports/<id>/photos/     a photo (update)
 *   DELETE site-services/appointment-reports/<id>/photos/<p>/ remove one (update)
 *   POST   site-services/appointment-reports/<id>/sign/       sign on the device (sign)
 *   POST   site-services/appointment-reports/<id>/sign-link/  a new sign link (sign)
 *   POST   site-services/appointment-reports/<id>/reopen/     back to a draft (reopen)
 *   GET    site-services/appointment-reports/choices/item/    the lines' items
 *   GET    site-services/appointment-reports/<id>/pdf/        the report as a PDF (view)
 *
 * PHOTOS AND SIGNATURES HAVE NO ADDRESS OF THEIR OWN (Q48): the record names
 * the API's checked download, fetched with the person's sign-in
 * (`requestBlob`, `PrivateImage`). The old Site Services reports keep
 * `service-reports/` and are untouched.
 */

import { request, requestBlob } from "../../../../../shared/api/request";
import { servicesApiPrefix } from "../../../../../shared/appContext";
import type { Address, ProductPreset } from "../../../../dms/sales/api/types";
import type { Appointment, AppointmentStatus } from "../../appointments/api/appointments";
import type { RequestAssetSummary } from "../../requests/api/requests";

export type ReportStatus = "DRAFT" | "SIGNED";

export interface ReportLine {
  id: string;
  /** Null for a line copied from an old work order line that had no item. */
  product_id: string | null;
  item_name: string;
  line_type: "SERVICE" | "PART";
  quantity: number;
  description: string;
}

export interface ReportPhoto {
  id: string;
  caption: string;
  /** The checked download, not a file address. */
  url: string;
  created_at: string;
}

export interface ReportHistoryEntry {
  at: string;
  by: string;
  by_name: string;
  to: ReportStatus;
  from?: ReportStatus;
  reason?: string;
}

export interface ServiceReport {
  owner?: { id: string; name: string } | null;
  id: string;
  sr_no: string;
  status: ReportStatus;
  appointment: {
    id: string;
    sa_no: string;
    status: AppointmentStatus;
    scheduled_date: string;
    start_time: string | null;
    end_time: string | null;
    started_at: string | null;
    completed_at: string | null;
  };
  work_order: Appointment["work_order"];
  customer: { id: string; name: string };
  assets: RequestAssetSummary[];
  address: Address;
  technician: { id: string; name: string } | null;
  findings: string;
  remarks: string;
  items: ReportLine[];
  photos: ReportPhoto[];
  technician_signature: { url: string; signed_at: string; signed_by_name: string } | null;
  customer_name: string;
  customer_signature: { url: string; signed_at: string } | null;
  customer_signed_via: "" | "DEVICE" | "LINK";
  /** Only for somebody who may send it, while the link is valid. */
  sign_link: { url: string; expires_at: string } | null;
  /**
   * What the person asking may do (the owner, 2026-12-09): `sign` -- as the
   * technician, or hand the device to the customer -- only on their OWN visit;
   * `send_sign_link` on their own or on the visit of somebody below them.
   */
  you: { sign: boolean; send_sign_link: boolean };
  history: ReportHistoryEntry[];
  territory_id: string;
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

/** A line as the form sends it: an item, or a copied line kept by its `id`. */
export interface ReportLineInput {
  id?: string;
  product_id?: string | null;
  quantity: number;
  description: string;
}

export interface ReportInput {
  owner_user_id?: string | null;
  findings: string;
  remarks: string;
  items: ReportLineInput[];
}

const base = (orgSlug: string) => `${servicesApiPrefix(orgSlug)}/appointment-reports`;

export function fetchServiceReports(orgSlug: string): Promise<ServiceReport[]> {
  return request<ServiceReport[]>(`${base(orgSlug)}/`);
}

export function createServiceReport(orgSlug: string, appointmentId: string): Promise<ServiceReport> {
  return request<ServiceReport>(`${base(orgSlug)}/`, {
    method: "POST",
    body: JSON.stringify({ appointment_id: appointmentId }),
  });
}

export function updateServiceReport(
  orgSlug: string,
  reportId: string,
  input: Partial<ReportInput>,
): Promise<ServiceReport> {
  return request<ServiceReport>(`${base(orgSlug)}/${reportId}/`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export function addReportPhoto(
  orgSlug: string,
  reportId: string,
  file: File,
  caption: string,
): Promise<ServiceReport> {
  const form = new FormData();
  form.append("file", file);
  if (caption.trim()) form.append("caption", caption.trim());
  return request<ServiceReport>(`${base(orgSlug)}/${reportId}/photos/`, {
    method: "POST",
    body: form,
  });
}

export function deleteReportPhoto(orgSlug: string, reportId: string, photoId: string) {
  return request<void>(`${base(orgSlug)}/${reportId}/photos/${photoId}/`, { method: "DELETE" });
}

/** Sign ON THE DEVICE: the technician first, then the customer (with their name). */
export function signServiceReport(
  orgSlug: string,
  reportId: string,
  body: { signer: "technician" | "customer"; signature: string; customer_name?: string },
): Promise<ServiceReport> {
  return request<ServiceReport>(`${base(orgSlug)}/${reportId}/sign/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** A NEW sign link: the old one stops working. */
export function makeSignLink(orgSlug: string, reportId: string): Promise<ServiceReport> {
  return request<ServiceReport>(`${base(orgSlug)}/${reportId}/sign-link/`, { method: "POST" });
}

export function reopenServiceReport(
  orgSlug: string,
  reportId: string,
  reason: string,
): Promise<ServiceReport> {
  return request<ServiceReport>(`${base(orgSlug)}/${reportId}/reopen/`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

/**
 * THE REPORT AS A PDF (the owner, 2026-12-09): built by the server on each
 * request, never saved; fetched with the person's sign-in, as its photos are.
 */
export function fetchServiceReportPdf(orgSlug: string, reportId: string): Promise<Blob> {
  return requestBlob(`${base(orgSlug)}/${reportId}/pdf/`);
}

/** An item a report line may be: NO PRICES (the owner, 2026-12-26) -- technicians write reports. */
export type ReportItemChoice = Pick<
  ProductPreset,
  "id" | "name" | "item_code" | "item_type" | "unit"
>;

export function fetchReportItemChoices(
  orgSlug: string,
  search: string,
  territory?: string | null,
): Promise<ReportItemChoice[]> {
  // R3: only items that fit the report's territory.
  const query = new URLSearchParams({ search, ...(territory ? { territory } : {}) });
  return request<ReportItemChoice[]>(`${base(orgSlug)}/choices/item/?${query.toString()}`);
}
