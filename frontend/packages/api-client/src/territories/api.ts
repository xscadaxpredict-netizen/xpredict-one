/**
 * The organisation's territory tree (the owner, 2026-11-24; ONE tree per
 * organisation and managed in the Admin panel -> Security & Controls ->
 * Territory Management since T2b, 2026-12-14). `/api/v1/orgs/<slug>/admin/territories/`.
 * Here, in the shared package, because both the Admin panel and DMS's pickers
 * (Users -> Edit's Territory, AMC Types) read it -- and neither may import the other.
 *
 * Also the tree's rules the screens need before a round trip: what each kind
 * is called, and what it may sit under. THE BACKEND DECIDES (C19); these only
 * keep the form from offering what the server would refuse.
 */

import { request } from "../request";
import type { WhyNot } from "../roles";

/** No "region" since 2026-12-22: the map is the geography tree's (Q152). */
export type TerritoryKind = "organisation" | "dealer" | "branch" | "warehouse";

/** A kind New Territory may create -- never a second organisation. */
export type NewTerritoryKind = Exclude<TerritoryKind, "organisation">;

/**
 * One box of the organisation's tree. Mirrors `TerritorySerializer` in
 * `backend/core/organizations/api/territory_serializers.py`. The list comes in
 * TREE ORDER: every box after its parent.
 */
export interface Territory {
  id: string;
  kind: TerritoryKind;
  /** The root's is the organisation's name. */
  name: string;
  /** Null for the root only. */
  parent_id: string | null;
  is_root: boolean;
  /** `disabled` reads "Closed". */
  status: "active" | "disabled";
  code: string | null;
  gstin: string;
  pan: string;
  contact_person: string;
  email: string;
  phone: string;
  city: string;
  state: string;
  postal_code: string;
  /** People placed AT this box (not under it), in any app, once each. */
  people_count: number;
  /**
   * The apps that run here (T3), by name. The organisation's box lists every
   * app it subscribes to; any other box only what is switched on there.
   */
  apps: TerritoryApp[];
  /**
   * Where it is on the map (the geography tree, 2026-12-22), or null. With
   * none, no app is switched on here and nobody is placed here -- the
   * organisation's own box apart.
   */
  location: { id: string; name: string } | null;
}

/** May apps be switched on and people placed here? Not without a location (2026-12-22). */
export function hasLocation(territory: Pick<Territory, "is_root" | "location">): boolean {
  return territory.is_root || territory.location !== null;
}

/** One app that runs at a territory (T3). */
export interface TerritoryApp {
  code: string;
  name: string;
}

/** What Edit sends: the details, and optionally a new parent. Never the kind or status. */
export interface TerritoryDetails {
  name: string;
  code: string | null;
  gstin: string;
  pan: string;
  contact_person: string;
  email: string;
  phone: string;
  city: string;
  state: string;
  postal_code: string;
}

/** What New Territory sends: the details, its kind, where it sits and its apps. */
export interface NewTerritory extends TerritoryDetails {
  kind: NewTerritoryKind;
  /** Null = directly under the organisation. */
  parent_id: string | null;
  /** The apps it runs from the start (T3), each one its parent runs. */
  apps: string[];
}

export const KIND_LABEL: Record<TerritoryKind, string> = {
  organisation: "Organisation",
  dealer: "Dealer",
  branch: "Branch",
  warehouse: "Warehouse",
};

/** The kinds New Territory offers, in the order the owner names them. */
export const NEW_KINDS: NewTerritoryKind[] = ["dealer", "branch", "warehouse"];

/**
 * WHAT MAY SIT UNDER WHAT -- `_ALLOWED_PARENTS` in
 * `backend/core/organizations/services.py`, which is the rule. A dealer sits
 * under the organisation; a branch only in a dealer; a warehouse anywhere but
 * under another warehouse. No regions (2026-12-22).
 */
export const ALLOWED_PARENTS: Record<NewTerritoryKind, TerritoryKind[]> = {
  dealer: ["organisation"],
  branch: ["dealer"],
  warehouse: ["organisation", "dealer", "branch"],
};

/** Said under the "Parent territory" box, so a short list is not a mystery. */
export const PARENT_HINT: Record<NewTerritoryKind, string> = {
  dealer: "A dealer's parent is the organisation.",
  branch: "A branch's parent is a dealer.",
  warehouse: "A warehouse's parent is the organisation, a dealer or a branch.",
};

export async function fetchTerritories(orgSlug: string): Promise<Territory[]> {
  return request<Territory[]>(`/api/v1/orgs/${orgSlug}/admin/territories/`);
}

/** New Territory; answers with the new box. */
export async function createTerritory(orgSlug: string, body: NewTerritory): Promise<Territory> {
  return request<Territory>(`/api/v1/orgs/${orgSlug}/admin/territories/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** Edit a box's details; answers with the box. */
export async function updateTerritory(
  orgSlug: string,
  territoryId: string,
  /** `parent_id`: a new parent moves it and everything under it (no separate Move). */
  body: TerritoryDetails & { parent_id?: string | null },
): Promise<Territory> {
  return request<Territory>(`/api/v1/orgs/${orgSlug}/admin/territories/${territoryId}/`, {
    method: "PUT",
    body: JSON.stringify(body),
  });
}

/**
 * The ORGANISATION's code (2026-11-26): its box takes its code and nothing
 * else. Records filed at the organisation are numbered with it (ENQ/HOF/...).
 */
export async function updateRootCode(
  orgSlug: string,
  territoryId: string,
  code: string,
): Promise<Territory> {
  return request<Territory>(`/api/v1/orgs/${orgSlug}/admin/territories/${territoryId}/`, {
    method: "PUT",
    body: JSON.stringify({ code }),
  });
}

/** Close or Reopen a box (never the root); answers with the box. */
export async function setTerritoryStatus(
  orgSlug: string,
  territoryId: string,
  action: "close" | "reopen",
): Promise<Territory> {
  return request<Territory>(
    `/api/v1/orgs/${orgSlug}/admin/territories/${territoryId}/${action}/`,
    { method: "POST" },
  );
}

/**
 * APPS PER TERRITORY (T3): Switch on -- `app` runs here from now on, one of its
 * parent's apps. Answers with the box.
 */
export async function switchOnApp(
  orgSlug: string,
  territoryId: string,
  app: string,
): Promise<Territory> {
  return request<Territory>(`/api/v1/orgs/${orgSlug}/admin/territories/${territoryId}/apps/`, {
    method: "POST",
    body: JSON.stringify({ app }),
  });
}

/** Switch off: refused, with the names and counts, while anything still needs it here. */
export async function switchOffApp(
  orgSlug: string,
  territoryId: string,
  app: string,
): Promise<Territory> {
  return request<Territory>(
    `/api/v1/orgs/${orgSlug}/admin/territories/${territoryId}/apps/${app}/`,
    { method: "DELETE" },
  );
}

/** Does `app` run at this box? The organisation runs every app it subscribes to. */
export function runsApp(territory: Territory, app: string): boolean {
  return territory.apps.some((running) => running.code === app);
}

/** "DMS and CRM" */
export function namesOf(apps: string[]): string {
  return apps.length <= 1
    ? (apps[0] ?? "")
    : `${apps.slice(0, -1).join(", ")} and ${apps[apps.length - 1] ?? ""}`;
}

/**
 * Somebody placed AT a territory in ONE app -- its People tab (2026-11-24; per
 * app since T3). Mirrors `TerritoryPersonSerializer`. `id` is their membership
 * id, as in DMS Users.
 */
export interface TerritoryPerson {
  id: string;
  first_name: string;
  last_name: string;
  email: string;
  /** Their role in that app. */
  role: { code: string; name: string } | null;
  /** Where else they work in that app, by name. */
  other_places: string[];
  access_status: "active" | "disabled";
  /** The territories ticked for them in that app (T4), beside their places. */
  can_see: { id: string; name: string }[];
  /** Every place they work at in that app, with ids: the picker locks them. */
  places: { id: string; name: string }[];
  /**
   * Assign users only: the apps they hold that this territory does not run, by
   * name -- they cannot be placed here until those go (2026-12-16).
   */
  apps_not_run_here: string[];
  /** Every app they hold, by name: placing and removing move all of them (2026-12-16). */
  apps: string[];
  /**
   * Assign users only: the apps they hold BY CODE, so the dialog can grey an
   * app somebody already has (2026-12-22: placing gives apps). Empty elsewhere.
   */
  held_apps: string[];
  /**
   * The People tab: why YOU may not remove them, or null (the owner,
   * 2026-12-23): only people under your Admin panel role. Null elsewhere.
   */
  why_not: WhyNot | null;
}

/**
 * One app given by placing somebody (the owner, 2026-12-22): its role, its
 * position (every app but the Admin panel) and "Can see records of" (T4).
 */
export interface PlacedApp {
  app: string;
  role: string;
  position: string | null;
  can_see: string[];
}

function peopleUrl(orgSlug: string, territoryId: string, rest = ""): string {
  return `/api/v1/orgs/${orgSlug}/admin/territories/${territoryId}/people/${rest}`;
}

export async function fetchTerritoryPeople(
  orgSlug: string,
  territoryId: string,
  app: string,
): Promise<TerritoryPerson[]> {
  return request<TerritoryPerson[]>(`${peopleUrl(orgSlug, territoryId)}?app=${app}`);
}

/**
 * Who Assign users may seat here and give apps to (2026-12-22): everybody who
 * has joined but the owner -- no longer one app's holders. `other_places` and
 * `apps_not_run_here` say why somebody is greyed; `held_apps` what they hold.
 */
export async function fetchTerritoryCandidates(
  orgSlug: string,
  territoryId: string,
): Promise<TerritoryPerson[]> {
  return request<TerritoryPerson[]>(peopleUrl(orgSlug, territoryId, "candidates/"));
}

/**
 * Assign users -- THE ONE DOOR THROUGH WHICH APPS ARE GIVEN (the owner,
 * 2026-12-22): each person is seated here and given `apps`, all or nothing.
 * Answers with the people here in `app` (the People tab's).
 */
export async function assignPeople(
  orgSlug: string,
  territoryId: string,
  app: string,
  users: string[],
  apps: PlacedApp[],
): Promise<TerritoryPerson[]> {
  return request<TerritoryPerson[]>(`${peopleUrl(orgSlug, territoryId)}?app=${app}`, {
    method: "POST",
    body: JSON.stringify({ users, apps }),
  });
}

/**
 * "Can see records of" (T4): EXACTLY these territories beside their places,
 * in one app. Each must run the app; their own places are seen by rule.
 */
export async function setCanSee(
  orgSlug: string,
  personId: string,
  app: string,
  territories: string[],
): Promise<{ can_see: { id: string; name: string }[] }> {
  return request<{ can_see: { id: string; name: string }[] }>(
    `/api/v1/orgs/${orgSlug}/admin/users/${personId}/apps/${app}/can-see/`,
    { method: "PUT", body: JSON.stringify({ territories }) },
  );
}

/** Remove: they work nowhere in `app` afterwards, and everything ticked for them goes. */
export async function removePerson(
  orgSlug: string,
  territoryId: string,
  app: string,
  personId: string,
): Promise<void> {
  await request<void>(`${peopleUrl(orgSlug, territoryId, `${personId}/`)}?app=${app}`, {
    method: "DELETE",
  });
}

/** What Delete would move -- the counts its dialog says (2026-11-24). */
export interface DeletePreview {
  records: number;
  people: number;
  /** Territories under it: Delete is refused while there are any. */
  children: number;
  /** The apps its people and records are in: the target must run every one (T3). */
  apps: string[];
}

export async function fetchDeletePreview(
  orgSlug: string,
  territoryId: string,
): Promise<DeletePreview> {
  return request<DeletePreview>(
    `/api/v1/orgs/${orgSlug}/admin/territories/${territoryId}/delete-preview/`,
  );
}

/** Delete: its records and people go to `transferTo`, then it is gone. */
export async function deleteTerritory(
  orgSlug: string,
  territoryId: string,
  transferTo: string,
): Promise<void> {
  await request<void>(`/api/v1/orgs/${orgSlug}/admin/territories/${territoryId}/`, {
    method: "DELETE",
    body: JSON.stringify({ transfer_to: transferTo }),
  });
}
