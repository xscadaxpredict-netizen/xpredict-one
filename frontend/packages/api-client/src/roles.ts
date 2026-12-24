/**
 * R2 (the owner, 2026-12-18): A DMS ROLE BELONGS TO A TERRITORY, and the
 * organisation may share its own with every territory. Who may HOLD which --
 * the server's `role_fits_territory()`, mirrored so every picker offers what
 * the save will take:
 *
 *   - a built-in role (no territory): anywhere;
 *   - the organisation's SHARED role: anywhere, placed nowhere included
 *     (only the organisation's roles are ever shared);
 *   - any other role: only somebody working at ITS territory -- for the
 *     organisation's unshared role, the organisation itself.
 *
 * `territoryId` null is somebody placed nowhere (or invited with no
 * territory): a built-in or a shared role only (the owner kept that rule).
 * The server checks again; this only narrows the list.
 */

export interface TerritoryScopedRole {
  /** Whose role it is; null for a built-in role or an app whose roles have no territory. */
  territory_id: string | null;
  /** The organisation shares it with every territory. */
  shared: boolean;
}

export function roleFitsTerritory(role: TerritoryScopedRole, territoryId: string | null): boolean {
  return role.territory_id === null || role.shared || role.territory_id === territoryId;
}

/** A role as a picker is told about it (the Admin panel's and DMS's, 2026-12-23). */
export interface GivableRole {
  /** Whether the viewer may give it. */
  grantable: boolean;
  /** Below the viewer's own role in that app. */
  below_yours: boolean;
}

/**
 * Why the viewer may not give this role, in a picker's words; null if they may.
 * Only roles below your own, holding nothing you do not (the owner,
 * 2026-12-23). The server checks again.
 */
export function whyNotGiven(role: GivableRole): string | null {
  if (role.grantable) return null;
  return role.below_yours ? "more than you hold" : "not below your role";
}

/**
 * Why the viewer may not act on a PERSON from the Admin panel (the owner,
 * 2026-12-23), as the server says it -- the Users list and a territory's People:
 * `self` your own row · `peer` another admin at your own territory (TB1) ·
 * `not_below` an equal or higher role, and the owner · `more_than_you` a lower
 * role holding something you do not.
 */
export type WhyNot = "self" | "peer" | "not_below" | "more_than_you";
