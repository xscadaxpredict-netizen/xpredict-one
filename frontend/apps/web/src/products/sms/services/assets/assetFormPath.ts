/**
 * The address of the asset form page (New Asset and Edit are their own page,
 * the big-form format), built in one place.
 *
 *   new:  /<org>/sms/services/assets/new?back=…
 *   edit: /<org>/sms/services/assets/<assetId>/edit?back=…
 */

import { servicesUiPrefix } from "../../../../shared/appContext";

export function assetsPath(orgSlug: string): string {
  return `${servicesUiPrefix(orgSlug)}/services/assets`;
}

export function assetFormPath({
  orgSlug,
  assetId,
  back,
}: {
  orgSlug: string;
  assetId?: string;
  back: string;
}): string {
  const base = assetsPath(orgSlug);
  const params = new URLSearchParams({ back });
  return `${assetId ? `${base}/${assetId}/edit` : `${base}/new`}?${params.toString()}`;
}

/** `back` if it is a page of this organisation's DMS, else the Assets list. */
export function assetBack(value: string | null, orgSlug: string): string {
  const fallback = assetsPath(orgSlug);
  const prefix = `${servicesUiPrefix(orgSlug)}/`;
  if (!value || !value.startsWith(prefix) || value.startsWith("//")) return fallback;
  return value;
}
