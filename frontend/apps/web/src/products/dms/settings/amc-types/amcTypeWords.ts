/**
 * Paths of DMS settings -> Masters -> AMC Types (2026-12-07).
 *
 *   list: /<org>/dms/settings/amc-types
 *   one:  /<org>/dms/settings/amc-types/<typeId>
 *   new:  /<org>/dms/settings/amc-types/new
 *   edit: /<org>/dms/settings/amc-types/<typeId>/edit
 */

export function amcTypesPath(orgSlug: string): string {
  return `/${orgSlug}/dms/settings/amc-types`;
}

export const coversPartsWord = (covers: boolean) =>
  covers ? "Labour and parts" : "Labour only (parts charged)";

/**
 * Why a type cannot be changed by this person (R4, 2026-12-19): the
 * organisation shares it. Shown greyed on Edit, Make inactive, Delete and the
 * documents. The same words as a shared item's.
 */
export const SHARED_NOTE = "Shared by the organisation: you can use it, not change it.";

/** Where a type is offered: on AMC plans, quotes and sales orders alike. */
export function offeredAt(type: { shared: boolean; territory_name: string }): string {
  return type.shared
    ? "AMC quotes, sales orders and plans at every territory"
    : `AMC quotes, sales orders and plans at ${type.territory_name} only`;
}
