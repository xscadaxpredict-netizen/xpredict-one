/**
 * The flat list `/territories/` sends, turned into a tree in one pass -- the
 * list comes in tree order, every box after its parent. No React here.
 */

import { KIND_LABEL, type Territory } from "./api";

export interface TreeNode {
  territory: Territory;
  parent: TreeNode | null;
  children: TreeNode[];
  /** Every territory under this one, at any depth. */
  below: number;
  /** People placed here AND anywhere under it. */
  people: number;
}

export interface Tree {
  /**
   * The top of the chart: the organisation -- or, for a TERRITORY ADMIN (TB1),
   * who is sent only their own territory and what is ticked for them, their
   * own territory (the first box, tree order).
   */
  root: TreeNode | null;
  byId: Map<string, TreeNode>;
}

export function buildTree(territories: Territory[]): Tree {
  const byId = new Map<string, TreeNode>();
  let root: TreeNode | null = null;

  for (const territory of territories) {
    // A box whose parent is not in the list (a territory admin's view, TB1)
    // hangs under the top: everything they see is under their own territory.
    const parent = territory.parent_id
      ? (byId.get(territory.parent_id) ?? (territory.is_root ? null : root))
      : null;
    const node: TreeNode = {
      territory,
      parent,
      children: [],
      below: 0,
      people: 0,
    };
    byId.set(territory.id, node);
    if (parent) parent.children.push(node);
    else if (territory.is_root || root === null) root = node;
  }

  // Counts from the bottom up: tree order reversed puts every child first.
  for (const node of [...byId.values()].reverse()) {
    node.people += node.territory.people_count;
    if (node.parent) {
      node.parent.below += node.below + 1;
      node.parent.people += node.people;
    }
  }

  return { root, byId };
}

/** The ids of every box above this one, nearest first. */
export function ancestorsOf(node: TreeNode): string[] {
  const ids: string[] = [];
  for (let up = node.parent; up; up = up.parent) ids.push(up.territory.id);
  return ids;
}

/** Does this box answer to the search: its name or its code, ignoring case. */
export function matchesSearch(territory: Territory, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return false;
  return `${territory.name} ${territory.code ?? ""}`.toLowerCase().includes(needle);
}

/** "2 below · 6 people" -- what a box says under its name. */
export function countsLine(node: TreeNode): string {
  const people = node.people === 1 ? "1 person" : `${String(node.people)} people`;
  return node.below > 0 ? `${String(node.below)} below · ${people}` : people;
}

/** Two letters for the panel's badge. */
export function initialsOf(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  const letters =
    words.length > 1
      ? words
          .slice(0, 2)
          .map((word) => word.charAt(0))
          .join("")
      : name.trim().slice(0, 2);
  return letters.toUpperCase();
}

/**
 * How a territory reads in every picker: its name, kind, and "closed" when it
 * is. NO DASHES in front (the owner, 2026-11-24) -- the list is in tree order.
 */
export function territoryLabel(node: TreeNode): string {
  const closed = node.territory.status === "disabled" ? ", closed" : "";
  return `${node.territory.name} (${KIND_LABEL[node.territory.kind]}${closed})`;
}

/**
 * One row of a "Can see records of" picker (T4b): a territory in tree order,
 * indented by `depth`.
 */
export interface SightRow {
  id: string;
  label: string;
  depth: number;
  /** One of their places: always seen, ticked and not changeable. */
  locked: boolean;
  /** Why it cannot be ticked ("doesn't run DMS"), or null. */
  blocked: string | null;
  /** The rows under it that may be ticked -- the "and everything under it" shortcut. */
  below: string[];
  /** Where it is on the map (the geography tree, 2026-12-22): the picker's sections. */
  location: { id: string; name: string } | null;
}

/**
 * The picker's rows for one app: THEIR OWN TERRITORY AND WHAT IS UNDER IT,
 * nothing else (the owner, 2026-12-15) -- never a territory beside theirs or
 * above it. Their place is locked and first, indented from 0; greyed where the
 * app does not run (a tick is only ever where it runs). Somebody placed nowhere
 * gets no rows. The shortcut ticks only what exists NOW.
 */
export function sightRows(
  tree: Tree,
  app: { code: string; name: string },
  locked: string[],
): SightRow[] {
  const lockedIds = new Set(locked);
  // THE ADMIN PANEL'S TICKS ARE PEOPLE, NOT RECORDS (TB1): a territory admin
  // manages people wherever they are ticked, whatever runs there.
  const runs = (node: TreeNode) =>
    app.code === "admin" || node.territory.apps.some((a) => a.code === app.code);
  const tickable = (node: TreeNode) => runs(node) && !lockedIds.has(node.territory.id);
  const under = (node: TreeNode): string[] =>
    node.children.flatMap((child) => [
      ...(tickable(child) ? [child.territory.id] : []),
      ...under(child),
    ]);
  // The place this row sits under (or is), nearest first -- or none.
  const placeAbove = (node: TreeNode): TreeNode | null => {
    for (let up: TreeNode | null = node; up; up = up.parent) {
      if (lockedIds.has(up.territory.id)) return up;
    }
    return null;
  };

  return [...tree.byId.values()].flatMap((node) => {
    const place = placeAbove(node);
    if (!place) return [];
    return [
      {
        id: node.territory.id,
        label: territoryLabel(node),
        depth: ancestorsOf(node).length - ancestorsOf(place).length,
        locked: lockedIds.has(node.territory.id),
        blocked: runs(node) ? null : `doesn't run ${app.name}`,
        below: under(node),
        location: node.territory.location,
      },
    ];
  });
}
