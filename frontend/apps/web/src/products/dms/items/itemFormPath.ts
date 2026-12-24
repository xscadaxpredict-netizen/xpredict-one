/**
 * The address of the item form page (2026-11-27: New Item and Edit are their
 * own page), built in one place.
 *
 *   new:  /<org>/dms/items/new?back=…
 *   edit: /<org>/dms/items/<itemId>/edit?back=…
 */

export function itemFormPath({
  orgSlug,
  itemId,
  back,
}: {
  orgSlug: string;
  itemId?: string;
  back: string;
}): string {
  const base = `/${orgSlug}/dms/items`;
  const params = new URLSearchParams({ back });
  return `${itemId ? `${base}/${itemId}/edit` : `${base}/new`}?${params.toString()}`;
}

/** `back` if it is a page of this organisation's DMS, else the Items list. */
export function itemBack(value: string | null, orgSlug: string): string {
  const fallback = `/${orgSlug}/dms/items`;
  if (!value || !value.startsWith(`/${orgSlug}/dms/`) || value.startsWith("//")) return fallback;
  return value;
}
