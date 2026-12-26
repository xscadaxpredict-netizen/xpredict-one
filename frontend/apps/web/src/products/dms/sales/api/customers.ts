/**
 * Sales -> Customers (the owner, 2026-11-26).
 *
 *   GET   customers/directory/   every customer you may see, with counts
 *   POST  customers/directory/   New Customer
 *   GET   customers/<id>/        one customer
 *   PATCH customers/<id>/        Edit customer
 *
 * `fetchCustomers()` in `enquiries.ts` is the enquiry form's picker: the same
 * customers (your territory and everything below it), without the counts.
 */

import { request } from "../../../../shared/api/request";
import { isAccountsRoute, isSmsRoute } from "../../../../shared/appContext";
import type { Customer } from "./types";

export interface CustomerRecord extends Customer {
  updated_at: string;
  /** Enquiries that name this customer. Not sent by SMS: they are DMS's (2026-12-26). */
  enquiry_count?: number;
  /** Its sales orders, any status (draft, confirmed, void). Not sent by SMS either. */
  order_count?: number;
  /**
   * Where it is filed, by name (2026-11-30): two customers may share a name
   * in two territories, and the list tells them apart by this.
   */
  territory_name: string;
}

/** One row of the Contact Persons table: `id` for a person kept, none for a new one. */
export interface ContactPersonInput {
  id?: string;
  salutation: string;
  first_name: string;
  last_name: string;
  email: string;
  work_phone: string;
  mobile: string;
  designation: string;
  department: string;
  is_primary: boolean;
}

/**
 * What New / Edit Customer sends (2026-12-01). Only the display name is
 * required. `contact_persons` is the WHOLE list: a person left out is removed.
 */
export interface CustomerInput {
  owner_user_id?: string | null;
  customer_type: Customer["customer_type"];
  name: string;
  company_name: string;
  email: string;
  work_phone: string;
  mobile: string;
  gst_treatment: Customer["gst_treatment"];
  gstin: string;
  place_of_supply: string;
  pan: string;
  payment_terms: Customer["payment_terms"];
  website: string;
  billing_address: Customer["billing_address"];
  shipping_address: Customer["shipping_address"];
  contact_persons: ContactPersonInput[];
}

const base = (orgSlug: string) => {
  if (isSmsRoute()) return `/api/v1/orgs/${orgSlug}/sms/customers`;
  if (isAccountsRoute()) return `/api/v1/orgs/${orgSlug}/accounts/customers`;
  return `/api/v1/orgs/${orgSlug}/dms/sales/customers`;
};

export function fetchCustomerDirectory(orgSlug: string): Promise<CustomerRecord[]> {
  return request<CustomerRecord[]>(`${base(orgSlug)}/directory/`);
}

export function fetchCustomerRecord(orgSlug: string, customerId: string): Promise<CustomerRecord> {
  return request<CustomerRecord>(`${base(orgSlug)}/${customerId}/`);
}

export function createCustomer(orgSlug: string, body: CustomerInput): Promise<CustomerRecord> {
  return request<CustomerRecord>(`${base(orgSlug)}/directory/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function updateCustomer(
  orgSlug: string,
  customerId: string,
  body: Partial<CustomerInput>,
): Promise<CustomerRecord> {
  return request<CustomerRecord>(`${base(orgSlug)}/${customerId}/`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}
