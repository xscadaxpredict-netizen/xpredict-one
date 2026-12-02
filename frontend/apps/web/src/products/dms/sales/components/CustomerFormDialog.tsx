/**
 * New Company / Edit company -- a WHITE DIALOG (the owner, 2026-11-26),
 * scrolling now that it holds more.
 *
 * A COMPANY (2026-11-30): its name (the only required field), email, and a
 * billing and a shipping address (Street 1, Street 2, City, State, Zip Code,
 * Country -- Zoho's block; "Same as billing" copies it). Contacts are their
 * own records, attached on Sales -> Contacts. Also opened from the New
 * Enquiry page's "+ New Company". One name per
 * territory: a taken name comes back as 409 `customer_name_taken` and is shown
 * on the Name field. Editing changes the customer only -- enquiries and quotes
 * keep what they were written with.
 *
 * Mounted only while open (the screen decides), so it starts from the
 * customer it is given and two copies never share field ids.
 */

import { useEffect, useRef, useState, type FormEvent } from "react";
import { XIcon } from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import { formDialogStyles as form } from "@xpredict/ui";

import { useAccess } from "../../../../shell/access";
import { useCreateCustomer, useUpdateCustomer } from "../hooks/useCustomerDirectory";
import type { CustomerInput, CustomerRecord } from "../api/customers";
import type { Address } from "../api/types";
import { apiErrorMessage } from "../../shared/api/errorMessage";
import { GST_STATES, cleanGstin, looksLikeGstin } from "../../shared/gstStates";

type AddressKind = "billing_address" | "shipping_address";

const BLANK_ADDRESS: Address = {
  street1: "",
  street2: "",
  city: "",
  state: "",
  zip_code: "",
  country: "",
};

/** The block's parts in the order the form shows them (the owner's screenshot). */
const ADDRESS_LABELS: [keyof Address, string][] = [
  ["street1", "Street 1"],
  ["street2", "Street 2"],
  ["city", "City"],
  ["state", "State"],
  ["zip_code", "Zip Code"],
  ["country", "Country"],
];

interface CustomerFormDialogProps {
  /** Editing this customer; left out for a new one. */
  existing?: CustomerRecord;
  /** New Customer only: a name to start with (typed in the enquiry's picker). */
  initialName?: string;
  onClose: () => void;
  onSaved: (saved: CustomerRecord) => void;
}

export function CustomerFormDialog({
  existing,
  initialName,
  onClose,
  onSaved,
}: CustomerFormDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const access = useAccess();
  const allowed = access.can(existing ? "dms.customer.update" : "dms.customer.create");
  const [name, setName] = useState(existing?.name ?? initialName ?? "");
  const [email, setEmail] = useState(existing?.email ?? "");
  const [gstin, setGstin] = useState(existing?.gstin ?? "");
  const [addresses, setAddresses] = useState<Record<AddressKind, Address>>({
    billing_address: existing?.billing_address ?? BLANK_ADDRESS,
    shipping_address: existing?.shipping_address ?? BLANK_ADDRESS,
  });
  const [errors, setErrors] = useState<{ name?: string; gstin?: string; form?: string }>({});
  const create = useCreateCustomer();
  const update = useUpdateCustomer();
  const saving = create.isPending || update.isPending;

  useEffect(() => {
    const dialog = dialogRef.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);

  const setPart = (kind: AddressKind, part: keyof Address, value: string) =>
    setAddresses((current) => ({ ...current, [kind]: { ...current[kind], [part]: value } }));
  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim()) {
      setErrors({ name: "A company needs a name." });
      return;
    }
    const typedGstin = cleanGstin(gstin);
    if (typedGstin && !looksLikeGstin(typedGstin)) {
      setErrors({ gstin: "That is not a valid GSTIN. Check it against the registration certificate." });
      return;
    }
    const body: CustomerInput = {
      name,
      email,
      gstin: typedGstin,
      ...addresses,
    };
    const onError = (err: unknown) => {
      if (asProblem(err).code === "customer_name_taken") {
        setErrors({ name: apiErrorMessage(err, "That name is taken.") });
        return;
      }
      // The check digit is the server's to judge (422 on the field).
      const gstinError = asProblem(err).errors?.find((e) => e.field === "gstin");
      if (gstinError) {
        setErrors({ gstin: gstinError.detail });
        return;
      }
      setErrors({ form: apiErrorMessage(err, "The company was not saved. Please try again.") });
    };
    if (existing) {
      update.mutate({ customerId: existing.id, body }, { onSuccess: onSaved, onError });
    } else {
      create.mutate(body, { onSuccess: onSaved, onError });
    }
  };

  const addressBlock = (kind: AddressKind, title: string, extra?: React.ReactNode) => (
    <fieldset className={form.section}>
      <legend className={form.sectionTitle}>{title}</legend>
      {extra}
      {ADDRESS_LABELS.map(([part, label]) => (
        <div key={part} className={form.field}>
          <label className={form.label} htmlFor={`customer-${kind}-${part}`}>
            {label}
          </label>
          {part === "state" ? (
            // A PICK-LIST (2026-11-30): the state decides an invoice's tax
            // (CGST + SGST or IGST), so it must match the GST list exactly.
            // A state saved earlier as free text stays offered until changed.
            <select
              id={`customer-${kind}-${part}`}
              className={form.input}
              value={addresses[kind][part]}
              onChange={(event) => setPart(kind, part, event.target.value)}
            >
              <option value="">—</option>
              {addresses[kind][part] &&
                !GST_STATES.some((state) => state.name === addresses[kind][part]) && (
                  <option value={addresses[kind][part]}>{addresses[kind][part]}</option>
                )}
              {GST_STATES.map((state) => (
                <option key={state.code} value={state.name}>
                  {state.name}
                </option>
              ))}
            </select>
          ) : (
            <input
              id={`customer-${kind}-${part}`}
              className={form.input}
              value={addresses[kind][part]}
              onChange={(event) => setPart(kind, part, event.target.value)}
            />
          )}
        </div>
      ))}
    </fieldset>
  );

  return (
    <dialog
      ref={dialogRef}
      className={form.dialog}
      onClose={onClose}
      aria-labelledby="customer-dialog-title"
    >
      <div className={form.header}>
        <div>
          <h2 id="customer-dialog-title" className={form.title}>
            {existing ? "Edit Company" : "New Company"}
          </h2>
          <p className={form.description}>
            {existing
              ? "Enquiries and quotes already written keep the details they had."
              : "Enquiries can pick this company once it is added. Attach contacts on Sales → Contacts."}
          </p>
        </div>
        <button type="button" className={form.closeBtn} onClick={onClose} aria-label="Close">
          <XIcon size={20} aria-hidden="true" />
        </button>
      </div>

      <form className={form.form} onSubmit={handleSubmit} noValidate>
        <div className={form.body}>
          {!allowed && (
            <p className={form.hint}>You can view companies but not {existing ? "edit" : "add"} them.</p>
          )}
          <div className={form.field}>
            <label className={form.label} htmlFor="customer-name">
              Name<span className={form.required}>*</span>
            </label>
            <input
              id="customer-name"
              className={form.input}
              value={name}
              placeholder="e.g. Acme Foods Pvt Ltd"
              aria-invalid={errors.name ? true : undefined}
              aria-describedby={errors.name ? "customer-name-error" : undefined}
              onChange={(event) => {
                setName(event.target.value);
                setErrors({});
              }}
            />
            {errors.name && (
              <p id="customer-name-error" className={form.error}>
                {errors.name}
              </p>
            )}
          </div>
          <div className={form.field}>
            <label className={form.label} htmlFor="customer-email">
              Email
            </label>
            <input
              id="customer-email"
              type="email"
              className={form.input}
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </div>
          <div className={form.field}>
            <label className={form.label} htmlFor="customer-gstin">
              GSTIN
            </label>
            <input
              id="customer-gstin"
              className={form.input}
              value={gstin}
              maxLength={15}
              placeholder="Leave blank for an unregistered customer"
              aria-invalid={errors.gstin ? true : undefined}
              aria-describedby={errors.gstin ? "customer-gstin-error" : undefined}
              onChange={(event) => {
                setGstin(event.target.value.toUpperCase());
                setErrors({});
              }}
            />
            {errors.gstin && (
              <p id="customer-gstin-error" className={form.error}>
                {errors.gstin}
              </p>
            )}
          </div>

          {addressBlock("billing_address", "Billing address")}
          {addressBlock(
            "shipping_address",
            "Shipping address",
            <button
              type="button"
              className={form.btnSecondary}
              onClick={() =>
                setAddresses((current) => ({ ...current, shipping_address: current.billing_address }))
              }
            >
              Same as billing
            </button>,
          )}

          {errors.form && (
            <p className={form.error} role="alert">
              {errors.form}
            </p>
          )}
        </div>

        <div className={form.footer}>
          <button type="button" className={form.btnSecondary} onClick={onClose} disabled={saving}>
            Cancel
          </button>
          <button type="submit" className={form.btnPrimary} disabled={saving || !allowed}>
            {saving ? "Saving…" : existing ? "Save" : "Add Company"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
