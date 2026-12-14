import { useOrgMutation, useOrgQuery } from "../orgQuery";

import {
  assignPeople,
  fetchTerritoryCandidates,
  createTerritory,
  deleteTerritory,
  fetchDeletePreview,
  fetchTerritories,
  fetchTerritoryPeople,
  movePerson,
  removePerson,
  setTerritoryStatus,
  updateRootCode,
  updateTerritory,
  type NewTerritory,
  type TerritoryDetails,
} from "./api";

export const territoryKeys = {
  all: () => ["territories"] as const,
  people: (territoryId: string) => ["territories", territoryId, "people"] as const,
  deletePreview: (territoryId: string) => ["territories", territoryId, "delete-preview"] as const,
  /** DMS settings -> Users' own key: the same list, so the same cache entry. */
  candidates: () => ["dms", "settings", "users"] as const,
};

/*
 * A change here is also seen on DMS settings -> Users (each person's
 * territory names), so that list refreshes with the tree.
 */
const TERRITORIES_CHANGED = [territoryKeys.all(), territoryKeys.candidates()];

/** Who Assign users may place: DMS holders (DMS settings -> Users' list). */
export function useTerritoryCandidates() {
  return useOrgQuery({
    key: territoryKeys.candidates(),
    queryFn: (orgSlug) => fetchTerritoryCandidates(orgSlug),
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

/*
 * PLACING SOMEBODY changes the tree's counts, every People tab that lists them
 * (the territory key is a prefix of each one), DMS Users' Territory column and
 * the Admin panel's Dealers counts -- the same set as a territory change.
 */

/** Who works at this territory (its People tab). */
export function useTerritoryPeople(territoryId: string) {
  return useOrgQuery({
    key: territoryKeys.people(territoryId),
    queryFn: (orgSlug) => fetchTerritoryPeople(orgSlug, territoryId),
  });
}

/** Assign users: add this territory to where each works. */
export function useAssignPeople() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { territoryId: string; users: string[] }) =>
      assignPeople(orgSlug, variables.territoryId, variables.users),
    invalidates: TERRITORIES_CHANGED,
  });
}

/** Remove somebody from this territory. */
export function useRemovePerson() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { territoryId: string; personId: string }) =>
      removePerson(orgSlug, variables.territoryId, variables.personId),
    invalidates: TERRITORIES_CHANGED,
  });
}

/** Move somebody from this territory to another. */
export function useMovePerson() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { territoryId: string; personId: string; to: string }) =>
      movePerson(orgSlug, variables.territoryId, variables.personId, variables.to),
    invalidates: TERRITORIES_CHANGED,
  });
}

/** What Delete would move: records, people, territories under it. */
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
