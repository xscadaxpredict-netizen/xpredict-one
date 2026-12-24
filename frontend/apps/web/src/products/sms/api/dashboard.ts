/** SMS -> Dashboard (2026-12-24): `GET /orgs/<org>/sms/dashboard/`. */

import { request } from "../../../shared/api/request";
import type { AppointmentStatus } from "../services/appointments/api/appointments";
import type { RequestPriority } from "../services/requests/api/requests";

/** Each part is null for somebody who may not open the list it is about. */
export interface SmsDashboard {
  requests: { open: number; new: number; overdue: number } | null;
  work_orders: { open: number; in_progress: number; overdue: number } | null;
  visits: { today: number; overdue: number; unassigned: number } | null;
  reports_to_sign: number | null;
  amc: { active: number; ending: number } | null;
  maintenance: { due: number; missed: number } | null;
  assets: { active: number; under_amc: number } | null;
  /** Open visits from today on, the soonest first. */
  upcoming_visits: {
    id: string;
    sa_no: string;
    date: string;
    start_time: string | null;
    status: AppointmentStatus;
    customer: string;
    summary: string;
    /** "" while nobody is assigned. */
    technician: string;
  }[] | null;
  /** Open requests and work orders that are overdue or critical. */
  needs_action: {
    kind: "request" | "work_order";
    id: string;
    number: string;
    summary: string;
    customer: string;
    priority: RequestPriority;
    due_date: string | null;
    days_late: number;
  }[] | null;
  amc_ending: {
    id: string;
    amc_no: string;
    customer: string;
    plan_type: string;
    end_date: string;
    days_left: number;
  }[] | null;
  missed_visits: { id: string; sm_no: string; customer: string; asset: string; date: string }[] | null;
}

export function fetchSmsDashboard(orgSlug: string): Promise<SmsDashboard> {
  return request<SmsDashboard>(`/api/v1/orgs/${orgSlug}/sms/dashboard/`);
}
