/**
 * The words of Services -> Assets (2026-12-01), in one place for the list, the
 * panel and the form.
 */

import type { Asset, AssetStatus } from "./api/assets";

export const ASSET_STATUS_LABEL: Record<AssetStatus, string> = {
  ACTIVE: "Active",
  INACTIVE: "Inactive",
};

/** "Under warranty" / "Warranty ended" / "" (no expiry recorded) -- the server decides. */
export function warrantyWord(asset: Pick<Asset, "in_warranty">): string {
  if (asset.in_warranty === null) return "";
  return asset.in_warranty ? "Under warranty" : "Warranty ended";
}
