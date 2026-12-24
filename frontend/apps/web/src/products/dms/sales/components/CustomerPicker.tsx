/**
 * The enquiry's CUSTOMER field: search and pick a customer (the owner,
 * 2026-11-27; Zoho Inventory's Customer since 2026-12-01). A name nobody has is
 * offered as "+ Add new customer", which opens New Customer with it
 * (`onAddNew`) -- a dialog, from the enquiry and quote forms (2026-12-02). The shared field is `SearchPicker`.
 */

import type { Customer } from "../api/types";
import { primaryContact } from "./salesWords";
import { SearchPicker } from "../../../../shared/components/SearchPicker";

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
  /** The input's id, for its label; the enquiry form's by default. */
  inputId?: string;
}

export function CustomerPicker({ customers, inputId = "enq-customer", ...props }: CustomerPickerProps) {
  return (
    <SearchPicker
      {...props}
      items={customers}
      inputId={inputId}
      noun={{ one: "customer", many: "customers" }}
      meta={(c) => [primaryContact(c)?.name, primaryContact(c)?.phone, c.email].filter(Boolean).join(" · ")}
    />
  );
}
