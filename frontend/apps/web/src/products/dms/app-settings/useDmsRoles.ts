import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import {
  createDmsRole,
  deleteDmsRole,
  fetchDmsRoleBuilder,
  fetchDmsRoles,
  moveDmsRole,
  updateDmsRole,
  type DmsRoleInput,
} from "./roles";
import { dmsSettingsKeys } from "./useDmsUsers";

export const dmsRoleKeys = {
  roles: () => ["dms", "settings", "roles"] as const,
  builder: () => ["dms", "settings", "role-builder"] as const,
};

/*
 * A role saved or deleted changes the list, the builder's copy-from list, the
 * roles Add User / Edit offer, and the role names on the Users list.
 */
const ROLES_CHANGED = [
  dmsRoleKeys.roles(),
  dmsRoleKeys.builder(),
  dmsSettingsKeys.inviteRoles(),
  dmsSettingsKeys.users(),
];

/** DMS's roles: the Owner, the built-in ones, then the organisation's own. */
export function useDmsRoles() {
  return useOrgQuery({
    key: dmsRoleKeys.roles(),
    queryFn: (orgSlug) => fetchDmsRoles(orgSlug),
  });
}

/** New Role's grid, and every role's held permissions (`templates`). */
export function useDmsRoleBuilder() {
  return useOrgQuery({
    key: dmsRoleKeys.builder(),
    queryFn: (orgSlug) => fetchDmsRoleBuilder(orgSlug),
  });
}

export function useCreateDmsRole() {
  return useOrgMutation({
    mutationFn: (orgSlug, body: DmsRoleInput) => createDmsRole(orgSlug, body),
    invalidates: ROLES_CHANGED,
  });
}

export function useUpdateDmsRole() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { code: string; body: DmsRoleInput }) =>
      updateDmsRole(orgSlug, variables.code, variables.body),
    invalidates: ROLES_CHANGED,
  });
}

/** Move up / Move down (2026-12-23). */
export function useMoveDmsRole() {
  return useOrgMutation({
    mutationFn: (orgSlug, { code, direction }: { code: string; direction: "up" | "down" }) =>
      moveDmsRole(orgSlug, code, direction),
    invalidates: ROLES_CHANGED,
  });
}

export function useDeleteDmsRole() {
  return useOrgMutation({
    mutationFn: (orgSlug, code: string) => deleteDmsRole(orgSlug, code),
    invalidates: ROLES_CHANGED,
  });
}
