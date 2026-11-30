/**
 * Sales -> Contacts (the owner, 2026-11-30): people as their own records,
 * attached to a company or to none, as in Zoho.
 *
 *   GET    contacts/          every contact you may see
 *   GET    contacts/picker/   the same, for the enquiry form (on dms.enquiry.view)
 *   POST   contacts/          New Contact
 *   PATCH  contacts/<id>/     Edit (company_id attaches; null detaches)
 *   DELETE contacts/<id>/     Delete (refused while an enquiry is for it alone)
 */

import { request } from "../../shared/api/request";

export interface ContactRecord {
  id: string;
  name: string;
  email: string;
  phone: string;
  /** The company it is attached to; null for none. */
  company: { id: string; name: string } | null;
  /** Enquiries you can see that name it. */
  enquiry_count: number;
  created_at: string;
  updated_at: string;
}

export interface ContactInput {
  name: string;
  email: string;
  phone: string;
  company_id: string | null;
}

const base = (orgSlug: string) => `/api/v1/orgs/${orgSlug}/dms/sales/contacts`;

export function fetchContacts(orgSlug: string): Promise<ContactRecord[]> {
  return request<ContactRecord[]>(`${base(orgSlug)}/`);
}

export function fetchContactPicker(orgSlug: string): Promise<ContactRecord[]> {
  return request<ContactRecord[]>(`${base(orgSlug)}/picker/`);
}

export function createContact(orgSlug: string, body: ContactInput): Promise<ContactRecord> {
  return request<ContactRecord>(`${base(orgSlug)}/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function updateContact(
  orgSlug: string,
  contactId: string,
  body: Partial<ContactInput>,
): Promise<ContactRecord> {
  return request<ContactRecord>(`${base(orgSlug)}/${contactId}/`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export function deleteContact(orgSlug: string, contactId: string): Promise<void> {
  return request<void>(`${base(orgSlug)}/${contactId}/`, { method: "DELETE" });
}
