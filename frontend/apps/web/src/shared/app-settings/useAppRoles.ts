import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import {
  createAppRole,
  deleteAppRole,
  fetchAppRoleBuilder,
  fetchAppRoles,
  moveAppRole,
  updateAppRole,
  type AppRoleInput,
} from "./roles";
import { useSettingsApp, type SettingsAppKey } from "./settingsApp";
import { settingsKeys } from "./useAppUsers";

export const roleKeys = {
  roles: (app: SettingsAppKey) => [app, "settings", "roles"] as const,
  builder: (app: SettingsAppKey) => [app, "settings", "role-builder"] as const,
};

/*
 * A role saved or deleted changes the list, the builder's copy-from list, the
 * roles Add User / Edit offer, and the role names on the Users list.
 */
const rolesChanged = (app: SettingsAppKey) => [
  roleKeys.roles(app),
  roleKeys.builder(app),
  settingsKeys.inviteRoles(app),
  settingsKeys.users(app),
];

/** The app's roles: its Owner, the built-in ones, then the organisation's own. */
export function useAppRoles() {
  const { key: app } = useSettingsApp();
  return useOrgQuery({
    key: roleKeys.roles(app),
    queryFn: (orgSlug) => fetchAppRoles(orgSlug, app),
  });
}

/** New Role's grid, and every role's held permissions (`templates`). */
export function useAppRoleBuilder() {
  const { key: app } = useSettingsApp();
  return useOrgQuery({
    key: roleKeys.builder(app),
    queryFn: (orgSlug) => fetchAppRoleBuilder(orgSlug, app),
  });
}

export function useCreateAppRole() {
  const { key: app } = useSettingsApp();
  return useOrgMutation({
    mutationFn: (orgSlug, body: AppRoleInput) => createAppRole(orgSlug, app, body),
    invalidates: rolesChanged(app),
  });
}

export function useUpdateAppRole() {
  const { key: app } = useSettingsApp();
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { code: string; body: AppRoleInput }) =>
      updateAppRole(orgSlug, app, variables.code, variables.body),
    invalidates: rolesChanged(app),
  });
}

/** Move up / Move down (2026-12-23). */
export function useMoveAppRole() {
  const { key: app } = useSettingsApp();
  return useOrgMutation({
    mutationFn: (orgSlug, { code, direction }: { code: string; direction: "up" | "down" }) =>
      moveAppRole(orgSlug, app, code, direction),
    invalidates: rolesChanged(app),
  });
}

export function useDeleteAppRole() {
  const { key: app } = useSettingsApp();
  return useOrgMutation({
    mutationFn: (orgSlug, code: string) => deleteAppRole(orgSlug, app, code),
    invalidates: rolesChanged(app),
  });
}
