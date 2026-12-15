import { useOrgMutation, useOrgQuery } from "../orgQuery";

import {
  assignPeople,
  createTerritory,
  deleteTerritory,
  fetchDeletePreview,
  fetchTerritories,
  fetchTerritoryCandidates,
  fetchTerritoryPeople,
  movePerson,
  removePerson,
  setCanSee,
  setTerritoryStatus,
  switchOffApp,
  switchOnApp,
  updateRootCode,
  updateTerritory,
  type NewTerritory,
  type TerritoryDetails,
} from "./api";

export const territoryKeys = {
  all: () => ["territories"] as const,
  people: (territoryId: string, app: string) =>
    ["territories", territoryId, "people", app] as const,
  candidates: (territoryId: string, app: string) =>
    ["territories", territoryId, "candidates", app] as const,
  deletePreview: (territoryId: string) => ["territories", territoryId, "delete-preview"] as const,
  /** DMS settings -> Users' own list: its Territory column follows every place change. */
  dmsUsers: () => ["dms", "settings", "users"] as const,
};

/*
 * A change here is also seen on DMS settings -> Users (each person's
 * territory names), so that list refreshes with the tree. Every People tab and
 * candidates list sits under the tree's key, so they refresh too.
 */
const TERRITORIES_CHANGED = [territoryKeys.all(), territoryKeys.dmsUsers()];

/** Who Assign users may place here in `app`: its holders, not placed here yet. */
export function useTerritoryCandidates(territoryId: string, app: string) {
  return useOrgQuery({
    key: territoryKeys.candidates(territoryId, app),
    queryFn: (orgSlug) => fetchTerritoryCandidates(orgSlug, territoryId, app),
  });
}

/** The organisation's whole territory tree, in tree order. */
export function useTerritories() {
  return useOrgQuery({
    key: territoryKeys.all(),
    queryFn: (orgSlug) => fetchTerritories(orgSlug),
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

/** Assign users: add this territory to where each works in `app`. */
export function useAssignPeople() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { territoryId: string; app: string; users: string[]; canSee?: string[] },
    ) =>
      assignPeople(
        orgSlug,
        variables.territoryId,
        variables.app,
        variables.users,
        variables.canSee ?? [],
      ),
    invalidates: TERRITORIES_CHANGED,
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

/** Move somebody from this territory to another, in `app`. */
export function useMovePerson() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { territoryId: string; app: string; personId: string; to: string },
    ) =>
      movePerson(orgSlug, variables.territoryId, variables.app, variables.personId, variables.to),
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
