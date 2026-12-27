/**
 * The endpoints of an app's own Users page (C78 amended; SMS's since
 * 2026-12-24): `/api/v1/orgs/<slug>/<app>/settings/`. Every call names the app.
 */

import { request } from "@xpredict/api-client";

import type { SettingsAppKey } from "./settingsApp";

/** The app's settings on the server. */
export function settingsUrl(orgSlug: string, app: SettingsAppKey): string {
  return `/api/v1/orgs/${orgSlug}/${app}/settings`;
}

/** Whether somebody can open the app now: `inactive` is either switch off, `pending` not yet joined. */
export type AppUserStatus = "active" | "inactive" | "pending";

/**
 * One row of an app's Users page. Mirrors `AppUserSerializer` in
 * `backend/core/organizations/api/app_settings_serializers.py`.
 */
export interface AppUser {
  /** A membership id, or an invitation id for somebody pending. */
  id: string;
  first_name: string;
  last_name: string;
  email: string;
  /** Every app has the owner by default: always the first row. */
  is_owner: boolean;
  /** Their role in the app. Null for the owner, who holds every app by rule. */
  role: { code: string; name: string } | null;
  /** Where they work. Empty for the owner (everywhere) and the pending. */
  territories: string[];
  /** The same places with their ids, for Edit's Territory field (2026-11-24). */
  places: { id: string; name: string }[];
  /** The territories ticked for them (T4): what they see in the app beside their places. */
  can_see: { id: string; name: string }[];
  status: AppUserStatus;
  /**
   * Their access to the app itself, which Deactivate / Activate switch: `disabled`
   * after Deactivate. Null for the owner and the pending, who have none to
   * switch. `status` is also `inactive` when their whole ACCOUNT is off.
   */
  access_status: "active" | "disabled" | null;
  /** Their position in the app (step 5, 2026-11-27); "Owner" for the owner. Null before one was required. */
  position: { id: string; name: string } | null;
  /** Their role is below YOURS, so they are yours to change (2026-12-23). */
  below_yours: boolean;
  /** Your own row: only your name is yours to change. */
  is_you: boolean;
}

/** A position Add User / Edit may give (step 5). Never the Owner position. */
export interface PositionChoice {
  id: string;
  name: string;
  reports_to: string;
}

export async function fetchPositionChoices(
  orgSlug: string,
  app: SettingsAppKey,
): Promise<PositionChoice[]> {
  return request<PositionChoice[]>(`${settingsUrl(orgSlug, app)}/position-choices/`);
}

export async function fetchAppUsers(
  orgSlug: string,
  app: SettingsAppKey,
): Promise<AppUser[]> {
  return request<AppUser[]>(`${settingsUrl(orgSlug, app)}/users/`);
}

/** A role Add User may give. */
export interface InvitableRole {
  code: string;
  name: string;
  /** One line on what the role does, shown under the picker. */
  summary: string;
  /** R2: whose role it is (null: built-in) -- a form narrows to what fits. */
  territory_id: string | null;
  /** The organisation shares it with every territory. */
  shared: boolean;
  /** Whether YOU may give it: below your own role, nothing you do not hold (2026-12-23). */
  grantable: boolean;
  /** Below your own role -- `whyNotGiven()` says which of the two it fails. */
  below_yours: boolean;
}

export async function fetchInviteRoles(
  orgSlug: string,
  app: SettingsAppKey,
): Promise<InvitableRole[]> {
  return request<InvitableRole[]>(`${settingsUrl(orgSlug, app)}/invite-roles/`);
}

/** A pending person's link, from the app's own door (2026-12-16): `user.create`, your reach. */
export async function fetchAppInviteLink(
  orgSlug: string,
  app: SettingsAppKey,
  userId: string,
): Promise<{ link: string; expires_at: string }> {
  return request<{ link: string; expires_at: string }>(
    `${settingsUrl(orgSlug, app)}/users/${userId}/invite-link/`,
  );
}

/** A new link for a pending person, killing the old one (C56), from the app's own door. */
export async function resendAppInvitation(
  orgSlug: string,
  app: SettingsAppKey,
  userId: string,
): Promise<void> {
  await request<void>(
    `${settingsUrl(orgSlug, app)}/users/${userId}/resend-invitation/`,
    { method: "POST" },
  );
}

/** Where Add User may place somebody (TC1): inside the inviter's reach, where the app runs. */
export interface InviteTerritories {
  /** The inviter is narrower than the organisation: they must choose one. */
  required: boolean;
  territories: { id: string; name: string; kind: string; depth: number }[];
}

export async function fetchInviteTerritories(
  orgSlug: string,
  app: SettingsAppKey,
): Promise<InviteTerritories> {
  return request<InviteTerritories>(`${settingsUrl(orgSlug, app)}/invite-territories/`);
}

/** What Add User sends. The app is implied: they are added from it. */
export interface NewAppInvitation {
  first_name: string;
  last_name: string;
  email: string;
  role: string;
  /** Required (step 5, 2026-11-27). */
  position: string;
  /** Where they will work (TC1); null leaves it for later (organisation-wide inviters). */
  territory: string | null;
}

/** Invite somebody into the app; answers with their new (pending) row. */
export async function inviteAppUser(
  orgSlug: string,
  app: SettingsAppKey,
  body: NewAppInvitation,
): Promise<AppUser> {
  return request<AppUser>(`${settingsUrl(orgSlug, app)}/users/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** What Edit sends: their details, their role in the app and -- once joined -- where they work. */
export interface AppUserEdit {
  first_name: string;
  last_name: string;
  email: string;
  role: string;
  /** Their position in the app: required; changing it is this Edit (the owner, 2026-11-27). */
  position: string;
  /** Exactly these territories (none allowed). Left out: their places stay. */
  territories?: string[];
  /** "Can see records of" (T4): exactly these, beside their places. Left out: kept. */
  can_see?: string[];
}

/** Edit: details and role. Answers with their row. */
export async function updateAppUser(
  orgSlug: string,
  app: SettingsAppKey,
  userId: string,
  body: AppUserEdit,
): Promise<AppUser> {
  return request<AppUser>(`${settingsUrl(orgSlug, app)}/users/${userId}/`, {
    method: "PUT",
    body: JSON.stringify(body),
  });
}

/** The roles Edit may give this person: those that fit where they work. */
export async function fetchPersonRoles(orgSlug: string, app: SettingsAppKey, userId: string): Promise<InvitableRole[]> {
  return request<InvitableRole[]>(`${settingsUrl(orgSlug, app)}/users/${userId}/roles/`);
}

/** Deactivate or Activate the app for them (not their account). Answers with their row. */
export async function setAppUserStatus(
  orgSlug: string,
  app: SettingsAppKey,
  userId: string,
  action: "activate" | "deactivate",
): Promise<AppUser> {
  return request<AppUser>(`${settingsUrl(orgSlug, app)}/users/${userId}/${action}/`, {
    method: "POST",
  });
}

/** Delete: take the app away. They stay in the organisation; an invitation to nothing else is cancelled. */
export async function removeAppUser(orgSlug: string, app: SettingsAppKey, userId: string): Promise<void> {
  await request<void>(`${settingsUrl(orgSlug, app)}/users/${userId}/`, {
    method: "DELETE",
  });
}
