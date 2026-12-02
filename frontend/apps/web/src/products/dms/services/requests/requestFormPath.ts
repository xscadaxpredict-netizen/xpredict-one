/**
 * The address of the request form page (New Request and Edit are their own
 * page, the big-form format), built in one place.
 *
 *   new:  /<org>/dms/services/requests/new?back=…
 *   edit: /<org>/dms/services/requests/<requestId>/edit?back=…
 */

export function requestsPath(orgSlug: string): string {
  return `/${orgSlug}/dms/services/requests`;
}

export function requestFormPath({
  orgSlug,
  requestId,
  back,
}: {
  orgSlug: string;
  requestId?: string;
  back: string;
}): string {
  const base = requestsPath(orgSlug);
  const params = new URLSearchParams({ back });
  return `${requestId ? `${base}/${requestId}/edit` : `${base}/new`}?${params.toString()}`;
}

/** `back` if it is a page of this organisation's DMS, else the Requests list. */
export function requestBack(value: string | null, orgSlug: string): string {
  const fallback = requestsPath(orgSlug);
  if (!value || !value.startsWith(`/${orgSlug}/dms/`) || value.startsWith("//")) return fallback;
  return value;
}
