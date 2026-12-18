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
