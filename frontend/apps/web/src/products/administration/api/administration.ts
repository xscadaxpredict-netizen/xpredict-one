/**
 * Administration's own endpoints, at `/api/v1/orgs/<org>/administration/` (2026-12-21).
 * Only the Home endpoint exists yet.
 */

import { request } from "../../../shared/api/request";
import type { AdministrationDashboard } from "./types";

export function base(orgSlug: string): string {
  return `/api/v1/orgs/${orgSlug}/administration`;
}

export function getDashboard(orgSlug: string): Promise<AdministrationDashboard> {
  return request<AdministrationDashboard>(`${base(orgSlug)}/dashboard/`);
}
