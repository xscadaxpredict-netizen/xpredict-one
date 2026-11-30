/**
 * Server state for Sales -> Contacts (2026-11-30). A save refreshes the
 * contacts, the companies (their panels list attached contacts) and the
 * enquiries (they show their contact).
 */

import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import {
  createContact,
  deleteContact,
  fetchContactPicker,
  fetchContacts,
  updateContact,
  type ContactInput,
} from "../api/contacts";
import { salesKeys } from "../api/keys";

const contactsKey = [...salesKeys.all(), "contacts"] as const;
const AFTER_A_WRITE = [contactsKey, [...salesKeys.all(), "customers"], salesKeys.enquiries()] as const;

export function useContacts() {
  return useOrgQuery({
    key: [...contactsKey, "list"],
    queryFn: (orgSlug) => fetchContacts(orgSlug),
  });
}

/** The enquiry form's picker (on `dms.enquiry.view`). */
export function useContactPicker() {
  return useOrgQuery({
    key: [...contactsKey, "picker"],
    queryFn: (orgSlug) => fetchContactPicker(orgSlug),
  });
}

export function useCreateContact() {
  return useOrgMutation({
    mutationFn: (orgSlug, body: ContactInput) => createContact(orgSlug, body),
    invalidates: AFTER_A_WRITE,
  });
}

export function useUpdateContact() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { contactId: string; body: Partial<ContactInput> }) =>
      updateContact(orgSlug, variables.contactId, variables.body),
    invalidates: AFTER_A_WRITE,
  });
}

export function useDeleteContact() {
  return useOrgMutation({
    mutationFn: (orgSlug, contactId: string) => deleteContact(orgSlug, contactId),
    invalidates: AFTER_A_WRITE,
  });
}
