/**
 * CONTACT PERSONS live inside their customer (the owner, 2026-12-01): they are
 * edited on New / Edit Customer, and there is no Contacts page any more. What
 * is left here is the enquiry form's picker.
 *
 *   GET contacts/picker/   the people of every customer you may see (dms.enquiry.view)
 */

import { request } from "../../shared/api/request";

/** A contact person the enquiry form offers, with the customer it brings. */
export interface ContactChoice {
  id: string;
  name: string;
  email: string;
  phone: string;
  customer: { id: string; name: string };
}

const base = (orgSlug: string) => `/api/v1/orgs/${orgSlug}/dms/sales/contacts`;

export function fetchContactPicker(orgSlug: string): Promise<ContactChoice[]> {
  return request<ContactChoice[]>(`${base(orgSlug)}/picker/`);
}
