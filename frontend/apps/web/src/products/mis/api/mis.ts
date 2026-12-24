/**
 * MIS's own endpoints, at `/api/v1/orgs/<org>/mis/` (2026-12-21).
 * Only the Home endpoint exists yet.
 */

import { request } from "../../../shared/api/request";
import type { MisDashboard } from "./types";

export function base(orgSlug: string): string {
  return `/api/v1/orgs/${orgSlug}/mis`;
}

export function getDashboard(orgSlug: string): Promise<MisDashboard> {
  return request<MisDashboard>(`${base(orgSlug)}/dashboard/`);
}
