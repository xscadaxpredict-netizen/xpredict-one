/**
 * An app's own Roles page (2026-11-28, "like the Admin panel"; SMS's since
 * 2026-12-24): `/api/v1/orgs/<slug>/<app>/settings/roles/` and `.../role-builder/`.
 *
 * Mirrors the Admin panel's `PanelRole` / `RoleBuilder` shapes -- the backend
 * answers both with the same serializers -- written out here because a
 * product never imports the shell's Admin panel (the eslint boundary).
 */

import { request } from "@xpredict/api-client";
import type { RoleGridModule } from "@xpredict/ui";

import { settingsUrl } from "./api";
import type { SettingsAppKey } from "./settingsApp";

/** One row of the Roles list. */
export interface AppRole {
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
  /** R2: the territory it belongs to (null: built-in) and that territory's name. */
  territory_id: string | null;
  territory_name: string | null;
  /** The organisation shares it with every territory: they may give it, not change it. */
  shared: boolean;
  /**
   * Whether YOU may edit and delete it: the owner any; others their own
   * territory's, below their own role (2026-12-23).
   */
  editable: boolean;
  /**
   * THE ORDER (the owner, 2026-12-23), as the Admin panel's: 1 is the highest;
   * null for the Owner, above every role. The list comes in this order.
   */
  order: number | null;
  /** Whether YOU may give it, and whether it is below your own role. */
  grantable: boolean;
  below_yours: boolean;
  can_move_up: boolean;
  can_move_down: boolean;
}

/** A role "Copy permissions from" offers, and every role's held codes. */
export interface AppRoleTemplate {
  code: string;
  name: string;
  permissions: string[];
}

/** What New Role's grid draws: the app's section tree (no held modules). */
export interface AppRoleBuilder {
  modules: RoleGridModule[];
  templates: AppRoleTemplate[];
}

/** New Role's and Edit Role's form. */
export interface AppRoleInput {
  name: string;
  description: string;
  permissions: string[];
  /** Shared with every territory -- only an organisation role. Left out on Edit: unchanged. */
  shared?: boolean;
  /**
   * New Role only, the owner's to choose: the territory it belongs to, null for
   * the organisation. Anybody else's role goes to their own territory.
   */
  territory?: string | null;
}

export function fetchAppRoles(orgSlug: string, app: SettingsAppKey): Promise<AppRole[]> {
  return request<AppRole[]>(`${settingsUrl(orgSlug, app)}/roles/`);
}

export function fetchAppRoleBuilder(orgSlug: string, app: SettingsAppKey): Promise<AppRoleBuilder> {
  return request<AppRoleBuilder>(`${settingsUrl(orgSlug, app)}/role-builder/`);
}

export function createAppRole(orgSlug: string, app: SettingsAppKey, body: AppRoleInput): Promise<AppRole> {
  return request<AppRole>(`${settingsUrl(orgSlug, app)}/roles/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** Edit Role: the list REPLACES the role's permissions; the code never changes. */
export function updateAppRole(orgSlug: string, app: SettingsAppKey, code: string, body: AppRoleInput): Promise<AppRole> {
  return request<AppRole>(`${settingsUrl(orgSlug, app)}/roles/${code}/`, {
    method: "PUT",
    body: JSON.stringify(body),
  });
}

/** Move up / Move down among the roles you see; never past your own (403). */
export function moveAppRole(
  orgSlug: string,
  app: SettingsAppKey,
  code: string,
  direction: "up" | "down",
): Promise<AppRole[]> {
  return request<AppRole[]>(`${settingsUrl(orgSlug, app)}/roles/${code}/move/`, {
    method: "POST",
    body: JSON.stringify({ direction }),
  });
}

/** Refused with 409 `role_in_use` while anybody holds it. */
export async function deleteAppRole(orgSlug: string, app: SettingsAppKey, code: string): Promise<void> {
  await request<void>(`${settingsUrl(orgSlug, app)}/roles/${code}/`, { method: "DELETE" });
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

/** New Role's example name: one the app would really have. */
export const EXAMPLE_ROLE: Record<SettingsAppKey, string> = {
  dms: "Field Sales",
  sms: "Technician",
};

/**
 * Pages of the app that a role cannot be given yet, in words -- DMS's modules
 * that are not on its section tree. SMS's are all on its tree.
 */
export const PAGES_NOT_YET: Partial<Record<SettingsAppKey, string>> = {
  dms: "Tech Support and Tools join the role builder once they are rebuilt.",
};
