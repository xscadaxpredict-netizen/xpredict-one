/**
 * The enquiry's CUSTOMER field: search and pick a customer (the owner,
 * 2026-11-27; Zoho Inventory's Customer since 2026-12-01). A name nobody has is
 * offered as "+ Add new customer", which opens New Customer with it
 * (`onAddNew`). The shared field is `SearchPicker`.
 */

import type { Customer } from "../api/types";
import { primaryContact } from "./salesWords";
import { SearchPicker } from "./SearchPicker";

interface CustomerPickerProps {
  customers: Customer[] | undefined;
  value: string;
  selectedId: string | null;
  onType: (name: string) => void;
  onPick: (customer: Customer) => void;
  /** "+ Add new customer": open New Customer with this name. Left out: not offered. */
  onAddNew?: (name: string) => void;
  /** Read only (a won enquiry keeps its customer). */
  disabled?: boolean;
}

export function CustomerPicker({ customers, ...props }: CustomerPickerProps) {
  return (
    <SearchPicker
      {...props}
      items={customers}
      inputId="enq-customer"
      noun={{ one: "customer", many: "customers" }}
      meta={(c) => [primaryContact(c)?.name, primaryContact(c)?.phone, c.email].filter(Boolean).join(" · ")}
    />
  );
}
