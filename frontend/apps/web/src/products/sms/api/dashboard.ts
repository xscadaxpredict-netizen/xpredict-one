/** SMS -> Dashboard (2026-12-24): `GET /orgs/<org>/sms/dashboard/`. */

import { request } from "../../../shared/api/request";
import type { AppointmentStatus } from "../services/appointments/api/appointments";
import type { RequestPriority } from "../services/requests/api/requests";

export interface SmsDashboard {
  requests: { open: number; new: number; overdue: number };
  work_orders: { open: number; in_progress: number; overdue: number };
  visits: { today: number; overdue: number; unassigned: number };
  reports_to_sign: number;
  amc: { active: number; ending: number };
  maintenance: { due: number; missed: number };
  assets: { active: number; under_amc: number };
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
  }[];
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
  }[];
  amc_ending: {
    id: string;
    amc_no: string;
    customer: string;
    plan_type: string;
    end_date: string;
    days_left: number;
  }[];
  missed_visits: { id: string; sm_no: string; customer: string; asset: string; date: string }[];
}

export function fetchSmsDashboard(orgSlug: string): Promise<SmsDashboard> {
  return request<SmsDashboard>(`/api/v1/orgs/${orgSlug}/sms/dashboard/`);
}
