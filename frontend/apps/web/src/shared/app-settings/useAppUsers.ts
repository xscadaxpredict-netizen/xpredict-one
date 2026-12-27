import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { PEOPLE_CHANGED } from "../../shell/admin/hooks/useUsers";
import {
  fetchAppUsers,
  fetchInviteRoles,
  fetchInviteTerritories,
  fetchAppInviteLink,
  resendAppInvitation,
  fetchPositionChoices,
  fetchPersonRoles,
  inviteAppUser,
  removeAppUser,
  setAppUserStatus,
  updateAppUser,
  type AppUserEdit,
  type NewAppInvitation,
} from "./api";
import { useSettingsApp, type SettingsAppKey } from "./settingsApp";

/** One app's settings in the cache, relative to the organisation (`useOrgQuery` prefixes it). */
export const settingsKeys = {
  users: (app: SettingsAppKey) => [app, "settings", "users"] as const,
  inviteRoles: (app: SettingsAppKey) => [app, "settings", "invite-roles"] as const,
  inviteTerritories: (app: SettingsAppKey) => [app, "settings", "invite-territories"] as const,
  personRoles: (app: SettingsAppKey, userId: string) =>
    [app, "settings", "users", userId, "roles"] as const,
  positionChoices: (app: SettingsAppKey) => [app, "settings", "position-choices"] as const,
};

/** Everybody who holds the app, the owner first. */
export function useAppUsers() {
  const { key: app } = useSettingsApp();
  return useOrgQuery({
    key: settingsKeys.users(app),
    queryFn: (orgSlug) => fetchAppUsers(orgSlug, app),
  });
}

/** The roles Add User may give. */
export function useAppInviteRoles() {
  const { key: app } = useSettingsApp();
  return useOrgQuery({
    key: settingsKeys.inviteRoles(app),
    queryFn: (orgSlug) => fetchInviteRoles(orgSlug, app),
  });
}

/** A pending person's link from the app's own door (2026-12-16). A read: the token is left alone. */
export function useAppInviteLink() {
  const { key: app } = useSettingsApp();
  return useOrgMutation({
    mutationFn: (orgSlug, userId: string) => fetchAppInviteLink(orgSlug, app, userId),
  });
}

/** Resend a pending person's link from the app's own door (2026-12-16): a new token. */
export function useResendAppInvitation() {
  const { key: app } = useSettingsApp();
  return useOrgMutation({
    mutationFn: (orgSlug, userId: string) => resendAppInvitation(orgSlug, app, userId),
  });
}

/** Where Add User may place somebody, and whether they must choose (TC1). */
export function useAppInviteTerritories() {
  const { key: app } = useSettingsApp();
  return useOrgQuery({
    key: settingsKeys.inviteTerritories(app),
    queryFn: (orgSlug) => fetchInviteTerritories(orgSlug, app),
  });
}

/**
 * Invite somebody into the app. The new person is ALSO a person in the Admin
 * panel's Users list (a pending one, holding the app), so those lists refresh too.
 */
export function useInviteAppUser() {
  const { key: app } = useSettingsApp();
  return useOrgMutation({
    mutationFn: (orgSlug, body: NewAppInvitation) => inviteAppUser(orgSlug, app, body),
    invalidates: peopleChanged(app),
  });
}

/** The roles Edit may give one person. */
export function useAppPersonRoles(userId: string) {
  const { key: app } = useSettingsApp();
  return useOrgQuery({
    key: settingsKeys.personRoles(app, userId),
    queryFn: (orgSlug) => fetchPersonRoles(orgSlug, app, userId),
  });
}

/*
 * Every change below is ALSO visible in the Admin panel (the person's name, or
 * their tile for this app), so those lists refresh with this one.
 */
const peopleChanged = (app: SettingsAppKey) => [settingsKeys.users(app), ...PEOPLE_CHANGED];

/** Edit: their details and role. */
export function useUpdateAppUser() {
  const { key: app } = useSettingsApp();
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { userId: string; body: AppUserEdit }) =>
      updateAppUser(orgSlug, app, variables.userId, variables.body),
    invalidates: peopleChanged(app),
  });
}

/** Deactivate or Activate the app for them. */
export function useSetAppUserStatus() {
  const { key: app } = useSettingsApp();
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { userId: string; action: "activate" | "deactivate" }) =>
      setAppUserStatus(orgSlug, app, variables.userId, variables.action),
    invalidates: peopleChanged(app),
  });
}

/** Delete: take the app away from them. */
export function useRemoveAppUser() {
  const { key: app } = useSettingsApp();
  return useOrgMutation({
    mutationFn: (orgSlug, userId: string) => removeAppUser(orgSlug, app, userId),
    invalidates: peopleChanged(app),
  });
}

/** The positions Add User and Edit may give (step 5): the organisation's chart without the Owner position. */
export function useAppPositionChoices() {
  const { key: app } = useSettingsApp();
  return useOrgQuery({
    key: settingsKeys.positionChoices(app),
    queryFn: (orgSlug) => fetchPositionChoices(orgSlug, app),
  });
}
