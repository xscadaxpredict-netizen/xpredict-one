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
