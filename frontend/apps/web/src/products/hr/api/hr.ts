/**
 * HR's own endpoints, at `/api/v1/orgs/<org>/hr/` (2026-12-21).
 * Only the Home endpoint exists yet.
 */

import { request } from "../../../shared/api/request";
import type { HrDashboard } from "./types";

export function base(orgSlug: string): string {
  return `/api/v1/orgs/${orgSlug}/hr`;
}

export function getDashboard(orgSlug: string): Promise<HrDashboard> {
  return request<HrDashboard>(`${base(orgSlug)}/dashboard/`);
}
