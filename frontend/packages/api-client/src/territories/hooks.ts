import { useOrgMutation, useOrgQuery } from "../orgQuery";

import {
  assignPeople,
  createTerritory,
  deleteTerritory,
  fetchDeletePreview,
  fetchTerritories,
  fetchTerritoryCandidates,
  fetchTerritoryPeople,
  removePerson,
  setCanSee,
  setTerritoryStatus,
  switchOffApp,
  switchOnApp,
  updateRootCode,
  updateTerritory,
  type NewTerritory,
  type PlacedApp,
  type TerritoryDetails,
} from "./api";

export const territoryKeys = {
  all: () => ["territories"] as const,
  people: (territoryId: string, app: string) =>
    ["territories", territoryId, "people", app] as const,
  candidates: (territoryId: string) => ["territories", territoryId, "candidates"] as const,
  deletePreview: (territoryId: string) => ["territories", territoryId, "delete-preview"] as const,
  /** An app's own Users page: its Territory column follows every place change. */
  appUsers: (app: "dms" | "sms") => [app, "settings", "users"] as const,
};

/*
 * A change here is also seen on each app's own Users page (DMS's, SMS's: each
 * person's territory names), so those lists refresh with the tree. Every People tab and
 * candidates list sits under the tree's key, so they refresh too.
 */
const TERRITORIES_CHANGED = [
  territoryKeys.all(),
  territoryKeys.appUsers("dms"),
  territoryKeys.appUsers("sms"),
];

/** Who Assign users may seat here and give apps to (2026-12-22). */
export function useTerritoryCandidates(territoryId: string) {
  return useOrgQuery({
    key: territoryKeys.candidates(territoryId),
    queryFn: (orgSlug) => fetchTerritoryCandidates(orgSlug, territoryId),
  });
}

/** The organisation's whole territory tree, in tree order. */
export function useTerritories(options: { enabled?: boolean } = {}) {
  return useOrgQuery({
    key: territoryKeys.all(),
    queryFn: (orgSlug) => fetchTerritories(orgSlug),
    // Off for whoever may not read the tree (R3: only the owner's New Item asks).
    enabled: options.enabled ?? true,
  });
}

/** New Territory. */
export function useCreateTerritory() {
  return useOrgMutation({
    mutationFn: (orgSlug, body: NewTerritory) => createTerritory(orgSlug, body),
    invalidates: TERRITORIES_CHANGED,
  });
}

/** Edit a box's details. */
export function useUpdateTerritory() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { territoryId: string; body: TerritoryDetails & { parent_id?: string | null } },
    ) => updateTerritory(orgSlug, variables.territoryId, variables.body),
    invalidates: TERRITORIES_CHANGED,
  });
}

/** The organisation's own code (its box takes nothing else). */
export function useUpdateRootCode() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { territoryId: string; code: string }) =>
      updateRootCode(orgSlug, variables.territoryId, variables.code),
    invalidates: TERRITORIES_CHANGED,
  });
}

/** Close or Reopen a box. */
export function useSetTerritoryStatus() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { territoryId: string; action: "close" | "reopen" }) =>
      setTerritoryStatus(orgSlug, variables.territoryId, variables.action),
    invalidates: TERRITORIES_CHANGED,
  });
}

/** Switch an app on at a box (T3): one of its parent's apps. */
export function useSwitchOnApp() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { territoryId: string; app: string }) =>
      switchOnApp(orgSlug, variables.territoryId, variables.app),
    invalidates: TERRITORIES_CHANGED,
  });
}

/** Switch an app off at a box (T3); the server refuses while anything needs it there. */
export function useSwitchOffApp() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { territoryId: string; app: string }) =>
      switchOffApp(orgSlug, variables.territoryId, variables.app),
    invalidates: TERRITORIES_CHANGED,
  });
}

/*
 * PLACING SOMEBODY changes the tree's counts, every People tab that lists them
 * (the territory key is a prefix of each one) and DMS Users' Territory column
 * -- the same set as a territory change.
 */

/** Who works at this territory in `app` (its People tab). */
export function useTerritoryPeople(territoryId: string, app: string) {
  return useOrgQuery({
    key: territoryKeys.people(territoryId, app),
    queryFn: (orgSlug) => fetchTerritoryPeople(orgSlug, territoryId, app),
  });
}

/**
 * Assign users: seat them here and give them apps (2026-12-22). `alsoStale` is
 * what else the caller's screens show of people and apps -- the Admin panel's
 * Users and Applications lists live in the web app, not here.
 */
export function useAssignPeople(alsoStale: readonly (readonly unknown[])[] = []) {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { territoryId: string; app: string; users: string[]; apps: PlacedApp[] },
    ) =>
      assignPeople(orgSlug, variables.territoryId, variables.app, variables.users, variables.apps),
    invalidates: [...TERRITORIES_CHANGED, ...alsoStale],
  });
}

/** "Can see records of" (T4): exactly these territories beside their places. */
export function useSetCanSee() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { personId: string; app: string; territories: string[] },
    ) => setCanSee(orgSlug, variables.personId, variables.app, variables.territories),
    invalidates: TERRITORIES_CHANGED,
  });
}

/** Remove somebody from this territory, in `app`. */
export function useRemovePerson() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { territoryId: string; app: string; personId: string }) =>
      removePerson(orgSlug, variables.territoryId, variables.app, variables.personId),
    invalidates: TERRITORIES_CHANGED,
  });
}

/** What Delete would move: records, people, territories under it, and their apps. */
export function useDeletePreview(territoryId: string) {
  return useOrgQuery({
    key: territoryKeys.deletePreview(territoryId),
    queryFn: (orgSlug) => fetchDeletePreview(orgSlug, territoryId),
  });
}

/** Delete a territory, its records and people going to another. */
export function useDeleteTerritory() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { territoryId: string; transferTo: string }) =>
      deleteTerritory(orgSlug, variables.territoryId, variables.transferTo),
    invalidates: TERRITORIES_CHANGED,
  });
}
