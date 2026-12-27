/**
 * Server state for the roles a person can be given inside an app.
 *
 * `useOrgQuery`, not TanStack's `useQuery` — ESLint refuses the raw hooks
 * outside the two pre-organisation auth files. The org is prepended to the
 * cache key by the hook, so a key without it is not something you can write.
 */

import { asShown, useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import {
  createPanelRole,
  deletePanelRole,
  fetchPanelRoles,
  fetchRoleBuilder,
  fetchRoles,
  movePanelRole,
  type NewPanelRole,
  updatePanelRole,
} from "../api/roles";

export const roleKeys = {
  all: () => ["admin", "roles"] as const,
  panel: () => ["admin", "panel-roles"] as const,
  builder: () => ["admin", "role-builder"] as const,
};

interface UseRolesOptions {
  /** False while nothing needs them — the dialogs only ask once open. */
  enabled?: boolean;
}

export function useRoles({ enabled = true }: UseRolesOptions = {}) {
  return useOrgQuery({
    key: roleKeys.all(),
    queryFn: (orgSlug) => fetchRoles(orgSlug),
    enabled,
    /*
     * Reference data: built-in, identical for every organisation, and changing
     * only when Xpredict ships a new one (C28). An hour is still far more
     * often than it can actually change.
     *
     * STILL ORG-KEYED, despite being the same answer everywhere. The key is
     * not an optimisation — it is the thing that stops one organisation's
     * cached response being served to another, and the day roles stop being
     * identical is the day an unkeyed cache becomes a leak nobody looks for.
     */
    staleTime: 60 * 60 * 1000,
  });
}

/**
 * The Admin panel's roles for its Roles tab, with how many people hold each.
 * NOT reference data like `useRoles`: the counts change whenever somebody is
 * invited, made an admin or removed, so the default freshness applies.
 */
export function usePanelRoles({ enabled = true }: UseRolesOptions = {}) {
  return useOrgQuery({
    key: roleKeys.panel(),
    // A built-in role's summary is ours, so it takes the screens' words
    // (`asShown`); one the organisation wrote stays as it wrote it.
    queryFn: async (orgSlug) =>
      (await fetchPanelRoles(orgSlug)).map((role) =>
        role.built_in ? { ...role, summary: asShown(role.summary) } : role,
      ),
    // False for somebody without `admin.role.view`: a request bound to 403.
    enabled,
  });
}

/**
 * New Role's grid: the section tree and the roles to copy from. Its names are
 * the server's, shown as the screens name them (`asShown`).
 */
export function useRoleBuilder() {
  return useOrgQuery({
    key: roleKeys.builder(),
    queryFn: async (orgSlug) => {
      const builder = await fetchRoleBuilder(orgSlug);
      return {
        ...builder,
        modules: builder.modules.map((module) => ({
          ...module,
          rows: module.rows.map((row) => ({
            ...row,
            name: asShown(row.name),
            actions: row.actions.map((action) => ({ ...action, name: asShown(action.name) })),
          })),
        })),
      };
    },
  });
}

/**
 * Save a new role. The Roles tab and the copy-from list both change, and so
 * may the pickers' catalogue once app roles can be built.
 */
export function useCreatePanelRole() {
  return useOrgMutation({
    mutationFn: (orgSlug, body: NewPanelRole) => createPanelRole(orgSlug, body),
    invalidates: [roleKeys.panel(), roleKeys.builder(), roleKeys.all()],
  });
}

/** Edit Role. The row, its Modified By and its copy-from entry all change. */
export function useUpdatePanelRole() {
  return useOrgMutation({
    mutationFn: (orgSlug, { code, body }: { code: string; body: NewPanelRole }) =>
      updatePanelRole(orgSlug, code, body),
    invalidates: [roleKeys.panel(), roleKeys.builder(), roleKeys.all()],
  });
}

/** Move up / Move down (2026-12-23). The order changes everywhere roles are listed. */
export function useMovePanelRole() {
  return useOrgMutation({
    mutationFn: (orgSlug, { code, direction }: { code: string; direction: "up" | "down" }) =>
      movePanelRole(orgSlug, code, direction),
    invalidates: [roleKeys.panel(), roleKeys.builder(), roleKeys.all()],
  });
}

/**
 * Delete Role. The row and its copy-from entry go.
 *
 * `onDeleted` RUNS IN THE MUTATION'S OWN onSuccess, straight after the
 * refetches start -- not after `mutateAsync` resolves. The refetched list no
 * longer has the role, so the panel holding the ⋮ unmounts as soon as it
 * lands; navigating any later raced it and left "That role is not in …" on
 * screen (found by the test).
 */
export function useDeletePanelRole({ onDeleted }: { onDeleted?: () => void } = {}) {
  return useOrgMutation({
    mutationFn: (orgSlug, code: string) => deletePanelRole(orgSlug, code),
    invalidates: [roleKeys.panel(), roleKeys.builder(), roleKeys.all()],
    onSuccess: () => onDeleted?.(),
  });
}
