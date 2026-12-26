/**
 * The organisation's position chart (the Admin panel -> Security & Controls ->
 * Position, 2026-12-17). A change also refreshes what the app forms offer:
 * the Admin panel's position pickers and DMS settings' Add User / Edit.
 */

import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import {
  createPosition,
  deletePosition,
  fetchPositionPeople,
  fetchPositions,
  updatePosition,
  type PositionInput,
} from "../api/positions";

export const positionKeys = {
  all: () => ["admin", "positions"] as const,
  people: (positionId: string) =>
    ["admin", "positions", positionId, "people"] as const,
};

/*
 * Every People tab hangs off `all()`, so one invalidation refreshes them too.
 * The forms' choices are other keys: each app's picker
 * (`["admin", "applications", <app>, "positions"]`, under the applications
 * prefix) and each app's own Users page's (`[<app>, "settings", "position-choices"]`).
 */
const POSITIONS_CHANGED = [
  positionKeys.all(),
  ["admin", "applications"],
  ["dms", "settings", "position-choices"],
  ["sms", "settings", "position-choices"],
];

/** The organisation's whole chart, in chart order. */
export function usePositions() {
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
