/**
 * New Contact / Edit contact (the owner, 2026-11-30) -- a white dialog: name
 * (required), email, phone, and the COMPANY it is attached to, picked from
 * the companies you can see, or none. Also opened from the New Enquiry page.
 *
 * Mounted only while open (the screen decides), so it starts from the contact
 * it is given.
 */

import { useEffect, useRef, useState, type FormEvent } from "react";
import { XIcon } from "lucide-react";
import { formDialogStyles as form } from "@xpredict/ui";

import { useAccess } from "../../../../shell/access";
import type { ContactRecord } from "../api/contacts";
import { useCustomers } from "../hooks/useEnquiries";
import { useCreateContact, useUpdateContact } from "../hooks/useContacts";
import { apiErrorMessage } from "../../shared/api/errorMessage";

interface ContactFormDialogProps {
  existing?: ContactRecord;
  /** New Contact only: a company to attach it to from the start. */
  initialCompanyId?: string | null;
  /** New Contact only: a name to start with. */
  initialName?: string;
  onClose: () => void;
  onSaved: (saved: ContactRecord) => void;
}

export function ContactFormDialog({
  existing,
  initialCompanyId,
  initialName,
  onClose,
  onSaved,
}: ContactFormDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const allowed = useAccess().can(existing ? "dms.contact.update" : "dms.contact.create");
  const { data: companies } = useCustomers();
  const [name, setName] = useState(existing?.name ?? initialName ?? "");
  const [email, setEmail] = useState(existing?.email ?? "");
  const [phone, setPhone] = useState(existing?.phone ?? "");
  const [companyId, setCompanyId] = useState(existing?.company?.id ?? initialCompanyId ?? "");
  const [errors, setErrors] = useState<{ name?: string; form?: string }>({});
  const create = useCreateContact();
  const update = useUpdateContact();
  const saving = create.isPending || update.isPending;

  useEffect(() => {
    const dialog = dialogRef.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim()) {
      setErrors({ name: "A contact needs a name." });
      return;
    }
    const body = { name, email, phone, company_id: companyId || null };
    const onError = (err: unknown) =>
      setErrors({ form: apiErrorMessage(err, "The contact was not saved. Please try again.") });
    if (existing) {
      update.mutate({ contactId: existing.id, body }, { onSuccess: onSaved, onError });
    } else {
      create.mutate(body, { onSuccess: onSaved, onError });
    }
  };

  const text = (
    id: string,
    label: string,
    value: string,
    onChange: (value: string) => void,
    type = "text",
  ) => (
    <div className={form.field}>
      <label className={form.label} htmlFor={id}>
        {label}
      </label>
      <input
        id={id}
        type={type}
        className={form.input}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </div>
  );

  return (
    <dialog
      ref={dialogRef}
      className={form.dialog}
      onClose={onClose}
      aria-labelledby="contact-dialog-title"
    >
      <div className={form.header}>
        <div>
          <h2 id="contact-dialog-title" className={form.title}>
            {existing ? "Edit Contact" : "New Contact"}
          </h2>
          <p className={form.description}>A person, attached to a company or on their own.</p>
        </div>
        <button type="button" className={form.closeBtn} onClick={onClose} aria-label="Close">
          <XIcon size={20} aria-hidden="true" />
        </button>
      </div>

      <form className={form.form} onSubmit={handleSubmit} noValidate>
        <div className={form.body}>
          {!allowed && (
            <p className={form.hint}>You can view contacts but not {existing ? "edit" : "add"} them.</p>
          )}
          <div className={form.field}>
            <label className={form.label} htmlFor="contact-name">
              Name<span className={form.required}>*</span>
            </label>
            <input
              id="contact-name"
              className={form.input}
              value={name}
              aria-invalid={errors.name ? true : undefined}
              aria-describedby={errors.name ? "contact-name-error" : undefined}
              onChange={(event) => {
                setName(event.target.value);
                setErrors({});
              }}
            />
            {errors.name && (
              <p id="contact-name-error" className={form.error}>
                {errors.name}
              </p>
            )}
          </div>
          <div className={form.row}>
            {text("contact-email", "Email", email, setEmail, "email")}
            {text("contact-phone", "Phone", phone, setPhone, "tel")}
          </div>
          <div className={form.field}>
            <label className={form.label} htmlFor="contact-company">
              Company
            </label>
            <select
              id="contact-company"
              className={form.select}
              value={companyId}
              onChange={(event) => setCompanyId(event.target.value)}
            >
              <option value="">No company</option>
              {(companies ?? []).map((company) => (
                <option key={company.id} value={company.id}>
                  {company.name}
                </option>
              ))}
            </select>
          </div>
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
            {saving ? "Saving…" : existing ? "Save" : "Add Contact"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
