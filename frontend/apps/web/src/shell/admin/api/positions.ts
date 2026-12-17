/**
 * The Admin panel -> Security & Controls -> POSITION (the owner, 2026-12-17;
 * DMS settings' until then): the organisation's ONE reporting chart -- who
 * reports to whom, and so whose records each person sees (C72's WHOSE). Every
 * app but the Admin panel places its people on it, a position per app.
 * `/api/v1/orgs/<slug>/admin/positions/`.
 *
 *   GET    positions/             the chart, the Owner position first
 *   POST   positions/             New Position                     (admin.position.create)
 *   PUT    positions/<id>/        Edit; a new Reports to moves it  (admin.position.update)
 *   DELETE positions/<id>/        refused while used               (admin.position.delete)
 *   GET    positions/<id>/people/ who holds it, per app            (admin.position.view)
 *
 * `admin.position.*` is ORGANISATION-ONLY: never held at a territory.
 *
 * THE SERVER DECIDES (C19): one name per chart, never under itself, never the
 * top. The screens only say early what it would refuse.
 */

import { request } from "@xpredict/api-client";

/**
 * One position of the chart. Mirrors `PositionSerializer`. The list comes in
 * CHART ORDER: every position after the one it reports to.
 */
export interface Position {
  id: string;
  /** The top's is the organisation's name. */
  name: string;
  description: string;
  /** People in this position see each other's records (off by default). */
  share_with_peers: boolean;
  /** Whom it reports to; null for the top only. */
  parent_id: string | null;
  is_root: boolean;
  /** People who hold it, in any app, each counted once (not those below it). */
  people_count: number;
}

/** What New Position and Edit send. */
export interface PositionInput {
  name: string;
  description: string;
  share_with_peers: boolean;
  /** Null: reports to the organisation. On Edit, a new one moves it. */
  reports_to_id: string | null;
}

/**
 * One person holding a position IN ONE APP -- somebody holding it in DMS and
 * CRM is two rows. Mirrors `PositionPersonSerializer`.
 */
export interface PositionPerson {
  /** Their membership id. */
  id: string;
  first_name: string;
  last_name: string;
  email: string;
  /** The app they hold it in; "" for the owner, who holds the top in every app. */
  app: string;
  app_name: string;
  role: { code: string; name: string } | null;
  /** Where they work in that app, by name. */
  places: string[];
  access_status: "active" | "disabled";
}

const base = (orgSlug: string) =>
  `/api/v1/orgs/${orgSlug}/admin/positions/`;

export function fetchPositions(orgSlug: string): Promise<Position[]> {
  return request<Position[]>(base(orgSlug));
}

export function createPosition(
  orgSlug: string,
  body: PositionInput,
): Promise<Position> {
  return request<Position>(base(orgSlug), {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function updatePosition(
  orgSlug: string,
  positionId: string,
  body: PositionInput,
): Promise<Position> {
  return request<Position>(`${base(orgSlug)}${positionId}/`, {
    method: "PUT",
    body: JSON.stringify(body),
  });
}

export function deletePosition(
  orgSlug: string,
  positionId: string,
): Promise<void> {
  return request<void>(`${base(orgSlug)}${positionId}/`, { method: "DELETE" });
}

export function fetchPositionPeople(
  orgSlug: string,
  positionId: string,
): Promise<PositionPerson[]> {
  return request<PositionPerson[]>(`${base(orgSlug)}${positionId}/people/`);
}

// ---- The chart, built from the flat list (no React) -------------------------

export interface PositionNode {
  position: Position;
  parent: PositionNode | null;
  children: PositionNode[];
  /** Every position under this one, at any depth. */
  below: number;
}

export interface PositionChart {
  root: PositionNode | null;
  byId: Map<string, PositionNode>;
}

/** One pass: the list comes in chart order, each position after its parent. */
export function buildChart(positions: Position[]): PositionChart {
  const byId = new Map<string, PositionNode>();
  let root: PositionNode | null = null;
  for (const position of positions) {
    const parent = position.parent_id
      ? (byId.get(position.parent_id) ?? null)
      : null;
    const node: PositionNode = { position, parent, children: [], below: 0 };
    byId.set(position.id, node);
    if (parent) parent.children.push(node);
    else if (position.is_root) root = node;
  }
  for (const node of [...byId.values()].reverse()) {
    if (node.parent) node.parent.below += node.below + 1;
  }
  return { root, byId };
}

/** The ids of every position above this one, nearest first. */
export function positionsAbove(node: PositionNode): string[] {
  const ids: string[] = [];
  for (let up = node.parent; up; up = up.parent) ids.push(up.position.id);
  return ids;
}

/** Every position under this one, at any depth -- never somewhere it may report to. */
export function positionsUnder(node: PositionNode): Set<string> {
  const ids = new Set<string>();
  const walk = (at: PositionNode) => {
    for (const child of at.children) {
      ids.add(child.position.id);
      walk(child);
    }
  };
  walk(node);
  return ids;
}

/** "1 person" / "3 people". */
export function peopleWord(count: number): string {
  return count === 1 ? "1 person" : `${String(count)} people`;
}

/** "Ravi Kumar", else the email. */
export function personName(person: PositionPerson): string {
  return `${person.first_name} ${person.last_name}`.trim() || person.email;
}
