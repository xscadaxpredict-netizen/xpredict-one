/**
 * The organisation's geography tree (the Admin panel -> Security & Controls ->
 * Geography, 2026-12-22). Assigning territories also changes what Territory
 * Management shows (each territory's location), so that tree refreshes too.
 */

import { territoryKeys, useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import {
  assignTerritories,
  createLocation,
  deleteLocation,
  fetchLocations,
  fetchLocationTerritories,
  updateLocation,
  type LocationInput,
} from "../api/geography";

export const geographyKeys = {
  all: () => ["admin", "geography"] as const,
  territories: (locationId: string) =>
    ["admin", "geography", locationId, "territories"] as const,
};

/* Every Territories tab hangs off `all()`; Territory Management's tree is its own key. */
const GEOGRAPHY_CHANGED = [geographyKeys.all(), territoryKeys.all()];

/** The organisation's whole map, in tree order. */
export function useLocations() {
  return useOrgQuery({
    key: geographyKeys.all(),
    queryFn: (orgSlug) => fetchLocations(orgSlug),
  });
}

export function useCreateLocation() {
  return useOrgMutation({
    mutationFn: (orgSlug, body: LocationInput) => createLocation(orgSlug, body),
    invalidates: GEOGRAPHY_CHANGED,
  });
}

export function useUpdateLocation() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { locationId: string; body: LocationInput }) =>
      updateLocation(orgSlug, variables.locationId, variables.body),
    invalidates: GEOGRAPHY_CHANGED,
  });
}

export function useDeleteLocation() {
  return useOrgMutation({
    mutationFn: (orgSlug, locationId: string) => deleteLocation(orgSlug, locationId),
    invalidates: GEOGRAPHY_CHANGED,
  });
}

/** The territories assigned AT this location (its Territories tab). */
export function useLocationTerritories(locationId: string) {
  return useOrgQuery({
    key: geographyKeys.territories(locationId),
    queryFn: (orgSlug) => fetchLocationTerritories(orgSlug, locationId),
  });
}

/** + Assign territories: they move here from wherever they were. */
export function useAssignTerritories() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { locationId: string; territories: string[] }) =>
      assignTerritories(orgSlug, variables.locationId, variables.territories),
    invalidates: GEOGRAPHY_CHANGED,
  });
}
