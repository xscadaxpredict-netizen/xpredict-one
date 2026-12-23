/**
 * The Admin panel -> Security & Controls -> GEOGRAPHY (the owner, 2026-12-22):
 * the organisation's own free map, to which every territory is assigned. A
 * label only -- records are filtered by territory, never by location.
 * `/api/v1/orgs/<slug>/admin/geography/`.
 *
 *   GET    geography/                   the map, the top first
 *   POST   geography/                   New Location                  (admin.geography.create)
 *   PUT    geography/<id>/              Edit; a new parent moves it   (admin.geography.update)
 *   DELETE geography/<id>/              refused while used            (admin.geography.delete)
 *   GET    geography/<id>/territories/  the territories assigned here (admin.geography.view)
 *   POST   geography/<id>/territories/  Assign territories (they move here)
 *                                                                     (admin.geography.assign_territories)
 *
 * `admin.geography.*` is ORGANISATION-ONLY. THE SERVER DECIDES (C19): one
 * name per map, never the top, never under itself; the screens only say early
 * what it would refuse.
 */

import { request } from "@xpredict/api-client";

/**
 * One location of the map. Mirrors `LocationSerializer`. The list comes in
 * TREE ORDER: every location after its parent. The top shows the organisation.
 */
export interface Location {
  id: string;
  name: string;
  /** Null for the top only. */
  parent_id: string | null;
  is_root: boolean;
  /** Territories assigned AT it (not those below it). */
  territory_count: number;
}

/** What New Location and Edit send. */
export interface LocationInput {
  name: string;
  /** Null: directly under the top. On Edit, a new one moves it. */
  parent_id: string | null;
}

/** A territory assigned to a location. Mirrors `LocationTerritorySerializer`. */
export interface LocationTerritory {
  id: string;
  name: string;
  kind: string;
  status: string;
  /** The territory it sits under, so two of one name are told apart. */
  parent_name: string;
}

const base = (orgSlug: string) => `/api/v1/orgs/${orgSlug}/admin/geography/`;

export function fetchLocations(orgSlug: string): Promise<Location[]> {
  return request<Location[]>(base(orgSlug));
}

export function createLocation(orgSlug: string, body: LocationInput): Promise<Location> {
  return request<Location>(base(orgSlug), { method: "POST", body: JSON.stringify(body) });
}

export function updateLocation(
  orgSlug: string,
  locationId: string,
  body: LocationInput,
): Promise<Location> {
  return request<Location>(`${base(orgSlug)}${locationId}/`, {
    method: "PUT",
    body: JSON.stringify(body),
  });
}

export function deleteLocation(orgSlug: string, locationId: string): Promise<void> {
  return request<void>(`${base(orgSlug)}${locationId}/`, { method: "DELETE" });
}

export function fetchLocationTerritories(
  orgSlug: string,
  locationId: string,
): Promise<LocationTerritory[]> {
  return request<LocationTerritory[]>(`${base(orgSlug)}${locationId}/territories/`);
}

/** Each territory is now at this location, moving from wherever it was. */
export function assignTerritories(
  orgSlug: string,
  locationId: string,
  territories: string[],
): Promise<LocationTerritory[]> {
  return request<LocationTerritory[]>(`${base(orgSlug)}${locationId}/territories/`, {
    method: "POST",
    body: JSON.stringify({ territories }),
  });
}

// ---- The map, built from the flat list (no React) ---------------------------

export interface LocationNode {
  location: Location;
  parent: LocationNode | null;
  children: LocationNode[];
  /** Every location under this one, at any depth. */
  below: number;
}

export interface LocationMap {
  root: LocationNode | null;
  byId: Map<string, LocationNode>;
}

/** One pass: the list comes in tree order, each location after its parent. */
export function buildMap(locations: Location[]): LocationMap {
  const byId = new Map<string, LocationNode>();
  let root: LocationNode | null = null;
  for (const location of locations) {
    const parent = location.parent_id ? (byId.get(location.parent_id) ?? null) : null;
    const node: LocationNode = { location, parent, children: [], below: 0 };
    byId.set(location.id, node);
    if (parent) parent.children.push(node);
    else if (location.is_root) root = node;
  }
  for (const node of [...byId.values()].reverse()) {
    if (node.parent) node.parent.below += node.below + 1;
  }
  return { root, byId };
}

/** The ids of every location above this one, nearest first. */
export function locationsAbove(node: LocationNode): string[] {
  const ids: string[] = [];
  for (let up = node.parent; up; up = up.parent) ids.push(up.location.id);
  return ids;
}

/** Every location under this one, at any depth -- never somewhere it may move to. */
export function locationsUnder(node: LocationNode): Set<string> {
  const ids = new Set<string>();
  const walk = (at: LocationNode) => {
    for (const child of at.children) {
      ids.add(child.location.id);
      walk(child);
    }
  };
  walk(node);
  return ids;
}

/** "1 territory" / "3 territories". */
export function territoriesWord(count: number): string {
  return count === 1 ? "1 territory" : `${String(count)} territories`;
}
