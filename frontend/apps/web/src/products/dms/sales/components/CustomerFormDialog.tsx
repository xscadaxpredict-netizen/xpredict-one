/**
 * New Customer / Edit customer -- a WHITE DIALOG (the owner, 2026-11-26: a
 * handful of fields, so the small-form format, `formDialogStyles`).
 *
 * Name (required), contact person, phone, email, address, pincode -- the
 * customer holds the contact details; enquiries read them (2026-11-27). Also
 * opened from the New Enquiry page's "+ New Customer". One name per territory: a
 * taken name comes back as 409 `customer_name_taken` and is shown on the Name
 * field. Editing changes the customer only -- enquiries and quotes keep what
 * they were written with.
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
import { serverFieldErrors } from "./quoteValidation";
import { apiErrorMessage } from "../../shared/api/errorMessage";

type Errors = Partial<Record<keyof CustomerInput | "form", string>>;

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
  const [values, setValues] = useState<CustomerInput>({
    name: existing?.name ?? initialName ?? "",
    contact_person: existing?.contact_person ?? "",
    phone: existing?.phone ?? "",
    email: existing?.email ?? "",
    address: existing?.address ?? "",
    pincode: existing?.pincode ?? "",
  });
  const [errors, setErrors] = useState<Errors>({});
  const create = useCreateCustomer();
  const update = useUpdateCustomer();
  const saving = create.isPending || update.isPending;

  useEffect(() => {
    const dialog = dialogRef.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);

  const set = (key: keyof CustomerInput) => (value: string) => {
    setValues((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined, form: undefined }));
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!values.name.trim()) {
      setErrors({ name: "A customer needs a name." });
      return;
    }
    const onError = (err: unknown) => {
      if (asProblem(err).code === "customer_name_taken") {
        setErrors({ name: apiErrorMessage(err, "That name is taken.") });
        return;
      }
      setErrors(
        (serverFieldErrors(err) as Errors | null) ?? {
          form: apiErrorMessage(err, "The customer was not saved. Please try again."),
        },
      );
    };
    if (existing) {
      update.mutate({ customerId: existing.id, body: values }, { onSuccess: onSaved, onError });
    } else {
      create.mutate(values, { onSuccess: onSaved, onError });
    }
  };

  const field = (
    key: keyof CustomerInput,
    label: string,
    options: { required?: boolean; type?: string; placeholder?: string } = {},
  ) => (
    <div className={form.field}>
      <label className={form.label} htmlFor={`customer-${key}`}>
        {label}
        {options.required && <span className={form.required}>*</span>}
      </label>
      <input
        id={`customer-${key}`}
        className={form.input}
        type={options.type ?? "text"}
        value={values[key]}
        placeholder={options.placeholder}
        aria-invalid={errors[key] ? true : undefined}
        aria-describedby={errors[key] ? `customer-${key}-error` : undefined}
        onChange={(event) => set(key)(event.target.value)}
      />
      {errors[key] && (
        <p id={`customer-${key}-error`} className={form.error}>
          {errors[key]}
        </p>
      )}
    </div>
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
            {existing ? "Edit Customer" : "New Customer"}
          </h2>
          <p className={form.description}>
            {existing
              ? "Enquiries and quotes already written keep the details they had."
              : "Enquiries can pick this customer once it is added."}
          </p>
        </div>
        <button type="button" className={form.closeBtn} onClick={onClose} aria-label="Close">
          <XIcon size={20} aria-hidden="true" />
        </button>
      </div>

      <form className={form.form} onSubmit={handleSubmit} noValidate>
        <div className={form.body}>
          {!allowed && (
            <p className={form.hint}>You can view customers but not {existing ? "edit" : "add"} them.</p>
          )}
          {field("name", "Name", { required: true, placeholder: "e.g. Acme Foods Pvt Ltd" })}
          <div className={form.row}>
            {field("contact_person", "Contact person")}
            {field("phone", "Phone", { type: "tel" })}
          </div>
          {field("email", "Email", { type: "email" })}
          <div className={form.field}>
            <label className={form.label} htmlFor="customer-address">
              Address
            </label>
            <textarea
              id="customer-address"
              className={form.textarea}
              rows={2}
              value={values.address}
              onChange={(event) => set("address")(event.target.value)}
            />
          </div>
          {field("pincode", "Pincode", { placeholder: "e.g. 560001" })}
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
            {saving ? "Saving…" : existing ? "Save" : "Add Customer"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
