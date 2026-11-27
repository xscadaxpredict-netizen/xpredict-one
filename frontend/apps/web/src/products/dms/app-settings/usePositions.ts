import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import {
  createPosition,
  deletePosition,
  fetchPositionPeople,
  fetchPositions,
  updatePosition,
  type PositionInput,
} from "./positions";

export const positionKeys = {
  all: () => ["dms", "settings", "positions"] as const,
  people: (positionId: string) =>
    ["dms", "settings", "positions", positionId, "people"] as const,
};

/* Every People tab hangs off `all()`, so one invalidation refreshes them too. */
const POSITIONS_CHANGED = [positionKeys.all()];

/** DMS's whole chart, in chart order. */
export function useDmsPositions() {
  return useOrgQuery({
    key: positionKeys.all(),
    queryFn: (orgSlug) => fetchPositions(orgSlug),
  });
}

export function useCreatePosition() {
  return useOrgMutation({
    mutationFn: (orgSlug, body: PositionInput) => createPosition(orgSlug, body),
    invalidates: POSITIONS_CHANGED,
  });
}

export function useUpdatePosition() {
  return useOrgMutation({
    mutationFn: (
      orgSlug,
      variables: { positionId: string; body: PositionInput },
    ) => updatePosition(orgSlug, variables.positionId, variables.body),
    invalidates: POSITIONS_CHANGED,
  });
}

export function useDeletePosition() {
  return useOrgMutation({
    mutationFn: (orgSlug, positionId: string) =>
      deletePosition(orgSlug, positionId),
    invalidates: POSITIONS_CHANGED,
  });
}

/** Who holds this position (its People tab). */
export function usePositionPeople(positionId: string) {
  return useOrgQuery({
    key: positionKeys.people(positionId),
    queryFn: (orgSlug) => fetchPositionPeople(orgSlug, positionId),
  });
}
