/**
 * The address of the enquiry form page (the owner, 2026-11-27: New Enquiry and
 * Edit enquiry are their own page, as the quote form), built in one place so
 * the screens and `EnquiryFormScreen` agree on the names.
 *
 *   new:  /<org>/dms/sales/enquiries/new?back=…
 *   edit: /<org>/dms/sales/enquiries/<enquiryId>/edit?back=…
 *
 * `back` is where Cancel and the back arrow return to; it is checked by
 * `enquiryBack()` (this organisation's DMS only, never a crafted address).
 */

export function enquiryFormPath({
  orgSlug,
  enquiryId,
  back,
}: {
  orgSlug: string;
  enquiryId?: string;
  back: string;
}): string {
  const base = `/${orgSlug}/dms/sales/enquiries`;
  const params = new URLSearchParams({ back });
  return `${enquiryId ? `${base}/${enquiryId}/edit` : `${base}/new`}?${params.toString()}`;
}

/** `back` if it is a page of this organisation's DMS, else the Enquiries list. */
export function enquiryBack(value: string | null, orgSlug: string): string {
  const fallback = `/${orgSlug}/dms/sales/enquiries`;
  if (!value || !value.startsWith(`/${orgSlug}/dms/`) || value.startsWith("//")) return fallback;
  return value;
}
