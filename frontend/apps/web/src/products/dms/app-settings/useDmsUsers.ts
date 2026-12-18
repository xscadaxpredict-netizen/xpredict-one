import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { PEOPLE_CHANGED } from "../../../shell/admin/hooks/useUsers";
import {
  fetchDmsUsers,
  fetchInviteRoles,
  fetchInviteTerritories,
  fetchDmsInviteLink,
  resendDmsInvitation,
  fetchPositionChoices,
  fetchPersonRoles,
  inviteDmsUser,
  removeDmsUser,
  setDmsUserStatus,
  updateDmsUser,
  type DmsUserEdit,
  type NewDmsInvitation,
} from "./api";

/** Keys for DMS settings, relative to the organisation (`useOrgQuery` prefixes it). */
export const dmsSettingsKeys = {
  users: () => ["dms", "settings", "users"] as const,
  inviteRoles: () => ["dms", "settings", "invite-roles"] as const,
  inviteTerritories: () => ["dms", "settings", "invite-territories"] as const,
  personRoles: (userId: string) => ["dms", "settings", "users", userId, "roles"] as const,
  positionChoices: () => ["dms", "settings", "position-choices"] as const,
};

/** Everybody who holds DMS, the owner first (DMS settings -> Users). */
export function useDmsUsers() {
  return useOrgQuery({
    key: dmsSettingsKeys.users(),
    queryFn: (orgSlug) => fetchDmsUsers(orgSlug),
  });
}

/** The roles Add User may give: DMS's organisation-level roles. */
export function useDmsInviteRoles() {
  return useOrgQuery({
    key: dmsSettingsKeys.inviteRoles(),
    queryFn: (orgSlug) => fetchInviteRoles(orgSlug),
  });
}

/** A pending person's link from DMS's own door (2026-12-16). A read: the token is left alone. */
export function useDmsInviteLink() {
  return useOrgMutation({
    mutationFn: (orgSlug, userId: string) => fetchDmsInviteLink(orgSlug, userId),
  });
}

/** Resend a pending person's link from DMS's own door (2026-12-16): a new token. */
export function useResendDmsInvitation() {
  return useOrgMutation({
    mutationFn: (orgSlug, userId: string) => resendDmsInvitation(orgSlug, userId),
  });
}

/** Where Add User may place somebody, and whether they must choose (TC1). */
export function useDmsInviteTerritories() {
  return useOrgQuery({
    key: dmsSettingsKeys.inviteTerritories(),
    queryFn: (orgSlug) => fetchInviteTerritories(orgSlug),
  });
}

/**
 * Invite somebody into DMS. The new person is ALSO a person in the Admin
 * panel's Users list (a pending one, holding DMS), so those lists refresh too.
 */
export function useInviteDmsUser() {
  return useOrgMutation({
    mutationFn: (orgSlug, body: NewDmsInvitation) => inviteDmsUser(orgSlug, body),
    invalidates: DMS_PEOPLE_CHANGED,
  });
}

/** The roles Edit may give one person. */
export function useDmsPersonRoles(userId: string) {
  return useOrgQuery({
    key: dmsSettingsKeys.personRoles(userId),
    queryFn: (orgSlug) => fetchPersonRoles(orgSlug, userId),
  });
}

/*
 * Every change below is ALSO visible in the Admin panel (the person's name, or
 * their DMS tile), so those lists refresh with this one.
 */
// The position chart counts who holds each position, so it reloads too (step 5).
const DMS_PEOPLE_CHANGED = [
  dmsSettingsKeys.users(),
  ["dms", "settings", "positions"] as const,
  ...PEOPLE_CHANGED,
];

/** Edit: their details and DMS role. */
export function useUpdateDmsUser() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { userId: string; body: DmsUserEdit }) =>
      updateDmsUser(orgSlug, variables.userId, variables.body),
    invalidates: DMS_PEOPLE_CHANGED,
  });
}

/** Deactivate or Activate their DMS. */
export function useSetDmsUserStatus() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { userId: string; action: "activate" | "deactivate" }) =>
      setDmsUserStatus(orgSlug, variables.userId, variables.action),
    invalidates: DMS_PEOPLE_CHANGED,
  });
}

/** Delete: take DMS away from them. */
export function useRemoveDmsUser() {
  return useOrgMutation({
    mutationFn: (orgSlug, userId: string) => removeDmsUser(orgSlug, userId),
    invalidates: DMS_PEOPLE_CHANGED,
  });
}

/** The positions Add User and Edit may give (step 5): DMS's chart without the Owner position. */
export function useDmsPositionChoices() {
  return useOrgQuery({
    key: dmsSettingsKeys.positionChoices(),
    queryFn: (orgSlug) => fetchPositionChoices(orgSlug),
  });
}
