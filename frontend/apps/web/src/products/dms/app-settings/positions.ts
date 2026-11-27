/**
 * DMS settings -> Position and Sharing -> POSITION (position chart step 4,
 * 2026-11-27): DMS's reporting chart -- who reports to whom, and so whose
 * records each person sees (C72's WHOSE). `/api/v1/orgs/<slug>/dms/settings/positions/`.
 *
 *   GET    positions/             the chart, the organisation first
 *   POST   positions/             New Position                     (dms.position.create)
 *   PUT    positions/<id>/        Edit; a new Reports to moves it  (dms.position.update)
 *   DELETE positions/<id>/        refused while used               (dms.position.delete)
 *   GET    positions/<id>/people/ who holds it                     (dms.position.view)
 *
 * THE SERVER DECIDES (C19): one name per chart, never under itself, never the
 * top. The screens only say early what it would refuse.
 */

import { request } from "@xpredict/api-client";

/**
 * One position of the chart. Mirrors `DmsPositionSerializer`. The list comes
 * in CHART ORDER: every position after the one it reports to.
 */
export interface DmsPosition {
  id: string;
  /** The top's is the organisation's name. */
  name: string;
  description: string;
  /** People in this position see each other's records (off by default). */
  share_with_peers: boolean;
  /** Whom it reports to; null for the top only. */
  parent_id: string | null;
  is_root: boolean;
  /** People who hold it (not those below it). */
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

/** One person holding a position. Mirrors `PositionPersonSerializer`. */
export interface PositionPerson {
  /** Their membership id. */
  id: string;
  first_name: string;
  last_name: string;
  email: string;
  role: { code: string; name: string } | null;
  /** Where they work in DMS, by name. */
  places: string[];
  access_status: "active" | "disabled";
}

const base = (orgSlug: string) =>
  `/api/v1/orgs/${orgSlug}/dms/settings/positions/`;

export function fetchPositions(orgSlug: string): Promise<DmsPosition[]> {
  return request<DmsPosition[]>(base(orgSlug));
}

export function createPosition(
  orgSlug: string,
  body: PositionInput,
): Promise<DmsPosition> {
  return request<DmsPosition>(base(orgSlug), {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function updatePosition(
  orgSlug: string,
  positionId: string,
  body: PositionInput,
): Promise<DmsPosition> {
  return request<DmsPosition>(`${base(orgSlug)}${positionId}/`, {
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
  position: DmsPosition;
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
export function buildChart(positions: DmsPosition[]): PositionChart {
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
