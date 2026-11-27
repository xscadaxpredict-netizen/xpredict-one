/**
 * DMS settings -> Users & Roles -> Roles (2026-11-28, "like the Admin panel"):
 * `/api/v1/orgs/<slug>/dms/settings/roles/` and `.../role-builder/`.
 *
 * Mirrors the Admin panel's `PanelRole` / `RoleBuilder` shapes -- the backend
 * answers both with the same serializers -- written out here because a
 * product never imports the shell's Admin panel (the eslint boundary).
 */

import { request } from "@xpredict/api-client";
import type { RoleGridModule } from "@xpredict/ui";

/** One row of DMS's Roles list. */
export interface DmsRole {
  /** "owner" for the owner (a rule, not a role row), else the role's code. */
  code: string;
  name: string;
  summary: string;
  /** False for one this organisation made with New Role. */
  built_in: boolean;
  /** This organisation's people holding it: members and pending invitations. */
  users: number;
  /** Who last changed it -- null for a built-in role. */
  modified_by: string | null;
}

/** A role "Copy permissions from" offers, and every role's held codes. */
export interface DmsRoleTemplate {
  code: string;
  name: string;
  permissions: string[];
}

/** What New Role's grid draws: DMS's section tree (no held modules). */
export interface DmsRoleBuilder {
  modules: RoleGridModule[];
  templates: DmsRoleTemplate[];
}

/** New Role's and Edit Role's form. */
export interface DmsRoleInput {
  name: string;
  description: string;
  permissions: string[];
}

const BASE = (orgSlug: string) => `/api/v1/orgs/${orgSlug}/dms/settings`;

export function fetchDmsRoles(orgSlug: string): Promise<DmsRole[]> {
  return request<DmsRole[]>(`${BASE(orgSlug)}/roles/`);
}

export function fetchDmsRoleBuilder(orgSlug: string): Promise<DmsRoleBuilder> {
  return request<DmsRoleBuilder>(`${BASE(orgSlug)}/role-builder/`);
}

export function createDmsRole(orgSlug: string, body: DmsRoleInput): Promise<DmsRole> {
  return request<DmsRole>(`${BASE(orgSlug)}/roles/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** Edit Role: the list REPLACES the role's permissions; the code never changes. */
export function updateDmsRole(orgSlug: string, code: string, body: DmsRoleInput): Promise<DmsRole> {
  return request<DmsRole>(`${BASE(orgSlug)}/roles/${code}/`, {
    method: "PUT",
    body: JSON.stringify(body),
  });
}

/** Refused with 409 `role_in_use` while anybody holds it. */
export async function deleteDmsRole(orgSlug: string, code: string): Promise<void> {
  await request<void>(`${BASE(orgSlug)}/roles/${code}/`, { method: "DELETE" });
}

/** "Field Sales" -> "FS": the first letter of each of the first two words. */
export function roleInitials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word[0])
    .join("")
    .toUpperCase();
}
