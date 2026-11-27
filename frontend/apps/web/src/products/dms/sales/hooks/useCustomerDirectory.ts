/**
 * Server state for Sales -> Customers. A save refreshes every "customers" key:
 * this list and the enquiry form's picker. (Enquiries keep their own copy of
 * the customer's details on purpose, so they are not refetched.)
 */

import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import {
  createCustomer,
  fetchCustomerDirectory,
  updateCustomer,
  type CustomerInput,
} from "../api/customers";
import { salesKeys } from "../api/keys";

const everyCustomerKey = [...salesKeys.all(), "customers"] as const;

export function useCustomerDirectory() {
  return useOrgQuery({
    key: salesKeys.customerDirectory(),
    queryFn: (orgSlug) => fetchCustomerDirectory(orgSlug),
  });
}

export function useCreateCustomer() {
  return useOrgMutation({
    mutationFn: (orgSlug, body: CustomerInput) => createCustomer(orgSlug, body),
    invalidates: [everyCustomerKey],
  });
}

export function useUpdateCustomer() {
  return useOrgMutation({
    mutationFn: (orgSlug, variables: { customerId: string; body: Partial<CustomerInput> }) =>
      updateCustomer(orgSlug, variables.customerId, variables.body),
    invalidates: [everyCustomerKey],
  });
}
