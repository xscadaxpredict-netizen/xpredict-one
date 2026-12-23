/**
 * DMS settings' endpoints (C78 amended): `/api/v1/orgs/<slug>/dms/settings/`.
 */

import { request } from "@xpredict/api-client";

/** Whether somebody can open DMS now: `inactive` is either switch off, `pending` not yet joined. */
export type AppUserStatus = "active" | "inactive" | "pending";

/**
 * One row of DMS settings -> Users. Mirrors `AppUserSerializer` in
 * `backend/products/dms/app_settings/api/serializers.py`.
 */
export interface AppUser {
  /** A membership id, or an invitation id for somebody pending. */
  id: string;
  first_name: string;
  last_name: string;
  email: string;
  /** Every app has the owner by default: always the first row. */
  is_owner: boolean;
  /** Their DMS role. Null for the owner, who holds every app by rule. */
  role: { code: string; name: string } | null;
  /** Where DMS places them. Empty for the owner (everywhere) and the pending. */
  territories: string[];
  /** The same places with their ids, for Edit's Territory field (2026-11-24). */
  places: { id: string; name: string }[];
  /** The territories ticked for them (T4): what they see in DMS beside their places. */
  can_see: { id: string; name: string }[];
  status: AppUserStatus;
  /**
   * Their DMS access itself, which Deactivate / Activate switch: `disabled`
   * after Deactivate. Null for the owner and the pending, who have none to
   * switch. `status` is also `inactive` when their whole ACCOUNT is off.
   */
  access_status: "active" | "disabled" | null;
  /** Their DMS position (step 5, 2026-11-27); "Owner" for the owner. Null before one was required. */
  position: { id: string; name: string } | null;
  /** Their DMS role is below YOURS, so they are yours to change (2026-12-23). */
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

export async function fetchPositionChoices(orgSlug: string): Promise<PositionChoice[]> {
  return request<PositionChoice[]>(`/api/v1/orgs/${orgSlug}/dms/settings/position-choices/`);
}

export async function fetchDmsUsers(orgSlug: string): Promise<AppUser[]> {
  return request<AppUser[]>(`/api/v1/orgs/${orgSlug}/dms/settings/users/`);
}

/** A role Add User may give: DMS's organisation-level roles. */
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

export async function fetchInviteRoles(orgSlug: string): Promise<InvitableRole[]> {
  return request<InvitableRole[]>(`/api/v1/orgs/${orgSlug}/dms/settings/invite-roles/`);
}

/** A pending person's link, from DMS's own door (2026-12-16): `dms.user.create`, your reach. */
export async function fetchDmsInviteLink(
  orgSlug: string,
  userId: string,
): Promise<{ link: string; expires_at: string }> {
  return request<{ link: string; expires_at: string }>(
    `/api/v1/orgs/${orgSlug}/dms/settings/users/${userId}/invite-link/`,
  );
}

/** A new link for a pending person, killing the old one (C56), from DMS's own door. */
export async function resendDmsInvitation(orgSlug: string, userId: string): Promise<void> {
  await request<void>(
    `/api/v1/orgs/${orgSlug}/dms/settings/users/${userId}/resend-invitation/`,
    { method: "POST" },
  );
}

/** Where Add User may place somebody (TC1): inside the inviter's reach, where DMS runs. */
export interface InviteTerritories {
  /** The inviter is narrower than the organisation: they must choose one. */
  required: boolean;
  territories: { id: string; name: string; kind: string; depth: number }[];
}

export async function fetchInviteTerritories(orgSlug: string): Promise<InviteTerritories> {
  return request<InviteTerritories>(`/api/v1/orgs/${orgSlug}/dms/settings/invite-territories/`);
}

/** What Add User sends. DMS is implied: they are added from it. */
export interface NewDmsInvitation {
  first_name: string;
  last_name: string;
  email: string;
  role: string;
  /** Required (step 5, 2026-11-27). */
  position: string;
  /** Where they will work (TC1); null leaves it for later (organisation-wide inviters). */
  territory: string | null;
}

/** Invite somebody into DMS; answers with their new (pending) row. */
export async function inviteDmsUser(orgSlug: string, body: NewDmsInvitation): Promise<AppUser> {
  return request<AppUser>(`/api/v1/orgs/${orgSlug}/dms/settings/users/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** What Edit sends: their details, their DMS role and -- once joined -- where they work. */
export interface DmsUserEdit {
  first_name: string;
  last_name: string;
  email: string;
  role: string;
  /** Their DMS position: required; changing it is this Edit (the owner, 2026-11-27). */
  position: string;
  /** Exactly these territories (none allowed). Left out: their places stay. */
  territories?: string[];
  /** "Can see records of" (T4): exactly these, beside their places. Left out: kept. */
  can_see?: string[];
}

/** Edit: details and DMS role. Answers with their row. */
export async function updateDmsUser(
  orgSlug: string,
  userId: string,
  body: DmsUserEdit,
): Promise<AppUser> {
  return request<AppUser>(`/api/v1/orgs/${orgSlug}/dms/settings/users/${userId}/`, {
    method: "PUT",
    body: JSON.stringify(body),
  });
}

/** The roles Edit may give this person: DMS's roles at the level they are placed. */
export async function fetchPersonRoles(orgSlug: string, userId: string): Promise<InvitableRole[]> {
  return request<InvitableRole[]>(`/api/v1/orgs/${orgSlug}/dms/settings/users/${userId}/roles/`);
}

/** Deactivate or Activate their DMS (not their account). Answers with their row. */
export async function setDmsUserStatus(
  orgSlug: string,
  userId: string,
  action: "activate" | "deactivate",
): Promise<AppUser> {
  return request<AppUser>(`/api/v1/orgs/${orgSlug}/dms/settings/users/${userId}/${action}/`, {
    method: "POST",
  });
}

/** Delete: take DMS away. They stay in the organisation; an only-DMS invitation is cancelled. */
export async function removeDmsUser(orgSlug: string, userId: string): Promise<void> {
  await request<void>(`/api/v1/orgs/${orgSlug}/dms/settings/users/${userId}/`, {
    method: "DELETE",
  });
}
