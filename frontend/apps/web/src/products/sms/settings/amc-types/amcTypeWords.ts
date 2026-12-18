/**
 * Paths of DMS settings -> Masters -> AMC Types (2026-12-07).
 *
 *   list: /<org>/sms/settings/amc-types
 *   one:  /<org>/sms/settings/amc-types/<typeId>
 *   new:  /<org>/sms/settings/amc-types/new
 *   edit: /<org>/sms/settings/amc-types/<typeId>/edit
 */

export function amcTypesPath(orgSlug: string): string {
  return `/${orgSlug}/sms/settings/amc-types`;
}

export const coversPartsWord = (covers: boolean) =>
  covers ? "Labour and parts" : "Labour only (parts charged)";

/**
 * Why a type cannot be changed by this person (2026-12-08): it was made at a
 * territory above theirs. Shown greyed on Edit, Make inactive, Delete and the
 * documents.
 */
export function madeAboveNote(territoryName: string): string {
  return `Made at ${territoryName}. Only people there or above it can change it.`;
}
