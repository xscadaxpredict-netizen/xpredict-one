/**
 * The words of Services -> Assets (2026-12-01), in one place for the list, the
 * panel and the form.
 */

import type { Asset, AssetStatus } from "./api/assets";

export const ASSET_STATUS_LABEL: Record<AssetStatus, string> = {
  ACTIVE: "Active",
  INACTIVE: "Inactive",
};

/** Why a technician's ⋮ is greyed on the machine of their visit (2026-12-26). */
export const ASSET_BY_VISIT = "You see this asset because of a visit. You cannot change it.";

/** "Under warranty" / "Warranty ended" / "" (no expiry recorded) -- the server decides. */
export function warrantyWord(asset: Pick<Asset, "in_warranty">): string {
  if (asset.in_warranty === null) return "";
  return asset.in_warranty ? "Under warranty" : "Warranty ended";
}
