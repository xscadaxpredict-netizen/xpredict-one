/**
 * The enquiry's COMPANY field: search and pick a company (the owner,
 * 2026-11-27). A name nobody has is offered as "+ Add new company", which opens
 * New Company with it (`onAddNew`) -- there is no separate "+ New Company"
 * button any more (the owner, 2026-11-30). The shared field is `SearchPicker`.
 */

import type { Customer } from "../api/types";
import { firstContact } from "./salesWords";
import { SearchPicker } from "./SearchPicker";

interface CustomerPickerProps {
  /** The input's id, for its label (the enquiry's by default). */
  id?: string;
  customers: Customer[] | undefined;
  value: string;
  selectedId: string | null;
  onType: (name: string) => void;
  onPick: (customer: Customer) => void;
  /** "+ Add new company": open New Company with this name. Left out: not offered. */
  onAddNew?: (name: string) => void;
  /** Read only (a won enquiry keeps its company). */
  disabled?: boolean;
}

export function CustomerPicker({ id = "enq-customer", customers, ...props }: CustomerPickerProps) {
  return (
    <SearchPicker
      {...props}
      items={customers}
      inputId={id}
      noun={{ one: "company", many: "companies" }}
      meta={(c) => [firstContact(c)?.name, firstContact(c)?.phone, c.email].filter(Boolean).join(" · ")}
    />
  );
}
