/**
 * Research & Development's own endpoints, at `/api/v1/orgs/<org>/rnd/` (2026-12-21).
 * Only the Home endpoint exists yet.
 */

import { request } from "../../../shared/api/request";
import type { RndDashboard } from "./types";

export function base(orgSlug: string): string {
  return `/api/v1/orgs/${orgSlug}/rnd`;
}

export function getDashboard(orgSlug: string): Promise<RndDashboard> {
  return request<RndDashboard>(`${base(orgSlug)}/dashboard/`);
}
