/**
 * The enquiry form's contact-person picker (2026-12-01). Contact persons are
 * written through their customer (`useCustomerDirectory`), which refreshes this.
 */

import { useOrgQuery } from "@xpredict/api-client";

import { fetchContactPicker } from "../api/contacts";
import { salesKeys } from "../api/keys";

export const contactsKey = [...salesKeys.all(), "contacts"] as const;

/** The enquiry form's picker (on `dms.enquiry.view`). */
export function useContactPicker() {
  return useOrgQuery({
    key: [...contactsKey, "picker"],
    queryFn: (orgSlug) => fetchContactPicker(orgSlug),
  });
}
