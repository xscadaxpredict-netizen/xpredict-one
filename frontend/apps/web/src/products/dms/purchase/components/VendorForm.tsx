import { useRef, useState, type FormEvent, type ReactNode } from "react";
import { ArrowLeftIcon } from "lucide-react";
import { formDialogStyles as dialog, formPageStyles as page } from "@xpredict/ui";

import { useServiceAccess } from "../../../../shared/appContext";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import {
  GST_TREATMENT_LABEL,
  GSTIN_TREATMENTS,
  INDIAN_STATES,
  SALUTATIONS,
} from "../../sales/components/customerWords";
import type { Vendor, VendorContact, VendorWritePayload } from "../api/types";
import { useCreateVendor, useUpdateVendor } from "../hooks/usePurchase";
import { CreditDaysField, PRIORITY_LABEL } from "./CreditDaysField";
import styles from "../../sales/screens/CustomerForm.module.css";

type Tab = "other" | "address" | "people" | "bank";
type Errors = Partial<Record<"name" | "gstin" | "people" | "form", string>>;

const TABS: { id: Tab; label: string }[] = [
  { id: "other", label: "Other Details" },
  { id: "address", label: "Address" },
  { id: "people", label: "Contact Persons" },
  { id: "bank", label: "Bank Details" },
];

const BLANK_CONTACT: VendorContact = {
  salutation: "",
  first_name: "",
  last_name: "",
  email: "",
  work_phone: "",
  mobile: "",
  designation: "",
  department: "",
  is_primary: false,
};

const PERSON_FIELDS: [keyof VendorContact, string][] = [
  ["first_name", "First name"],
  ["last_name", "Last name"],
  ["email", "Email"],
  ["work_phone", "Work phone"],
  ["mobile", "Mobile"],
  ["designation", "Designation"],
  ["department", "Department"],
];

function initialValues(existing: Vendor | undefined, initialName = ""): VendorWritePayload {
  if (!existing) {
    return {
      name: initialName,
      company_name: "",
      salutation: "",
      first_name: "",
      last_name: "",
      email: "",
      work_phone: "",
      mobile: "",
      website: "",
      gst_treatment: "",
      gstin: "",
      pan: "",
      source_of_supply: "",
      payment_terms: "",
      credit_days: null,
      payment_priority: "NORMAL",
      billing_attention: "",
      billing_street1: "",
      billing_street2: "",
      billing_city: "",
      billing_state: "",
      billing_zip_code: "",
      billing_country: "India",
      billing_phone: "",
      shipping_attention: "",
      shipping_street1: "",
      shipping_street2: "",
      shipping_city: "",
      shipping_state: "",
      shipping_zip_code: "",
      shipping_country: "India",
      shipping_phone: "",
      bank_name: "",
      bank_account_name: "",
      bank_account_no: "",
      bank_ifsc: "",
      notes: "",
      contacts: [],
    };
  }
  return {
    name: existing.name,
    company_name: existing.company_name,
    salutation: existing.salutation,
    first_name: existing.first_name,
    last_name: existing.last_name,
    email: existing.email,
    work_phone: existing.work_phone,
    mobile: existing.mobile,
    website: existing.website,
    gst_treatment: existing.gst_treatment,
    gstin: existing.gstin,
    pan: existing.pan,
    source_of_supply: existing.source_of_supply,
    payment_terms: existing.payment_terms,
    credit_days: existing.credit_days,
    payment_priority: existing.payment_priority,
    billing_attention: existing.billing_attention,
    billing_street1: existing.billing_street1,
    billing_street2: existing.billing_street2,
    billing_city: existing.billing_city,
    billing_state: existing.billing_state,
    billing_zip_code: existing.billing_zip_code,
    billing_country: existing.billing_country || "India",
    billing_phone: existing.billing_phone,
    shipping_attention: existing.shipping_attention,
    shipping_street1: existing.shipping_street1,
    shipping_street2: existing.shipping_street2,
    shipping_city: existing.shipping_city,
    shipping_state: existing.shipping_state,
    shipping_zip_code: existing.shipping_zip_code,
    shipping_country: existing.shipping_country || "India",
    shipping_phone: existing.shipping_phone,
    bank_name: existing.bank_name,
    bank_account_name: existing.bank_account_name,
    bank_account_no: existing.bank_account_no,
    bank_ifsc: existing.bank_ifsc,
    notes: existing.notes,
    contacts: existing.contacts.map((c) => ({ ...c })),
  };
}

interface VendorFormProps {
  variant: "page" | "dialog";
  existing?: Vendor;
  initialName?: string;
  onCancel: () => void;
  onSaved: (saved: Vendor) => void;
}

export function VendorForm({
  variant,
  existing,
  initialName = "",
  onCancel,
  onSaved,
}: VendorFormProps) {
  const access = useServiceAccess();
  const allowed = existing ? access.can("dms.order.update") : access.can("dms.order.create");
  const createVendor = useCreateVendor();
  const updateVendor = useUpdateVendor();
  const saving = createVendor.isPending || updateVendor.isPending;

  const [values, setValues] = useState<VendorWritePayload>(() =>
    initialValues(existing, initialName),
  );
  const [nameTyped, setNameTyped] = useState(Boolean(existing || initialName));
  const [tab, setTab] = useState<Tab>("other");
  const [errors, setErrors] = useState<Errors>({});
  const bannerRef = useRef<HTMLParagraphElement>(null);

  const formId = variant === "dialog" ? "vendor-dialog-form" : "vendor-page-form";
  const people = values.contacts ?? [];
  const primaryIndex = Math.max(
    0,
    people.findIndex((p) => p.is_primary),
  );
  const primary = people[primaryIndex] ?? BLANK_CONTACT;

  const change = (patch: Partial<VendorWritePayload>) => {
    setValues((current) => {
      const next = { ...current, ...patch };
      if (!nameTyped && patch.company_name !== undefined) {
        next.name = patch.company_name;
      }
      return next;
    });
    setErrors({});
  };

  const changePrimary = (patch: Partial<VendorContact>) => {
    setValues((current) => {
      const list = [...(current.contacts ?? [])];
      if (list.length === 0) {
        list.push({ ...BLANK_CONTACT, is_primary: true, ...patch });
      } else {
        list[primaryIndex] = { ...list[primaryIndex]!, ...patch, is_primary: true };
      }
      const next = { ...current, contacts: list };
      if (!nameTyped && !current.company_name) {
        const full = [list[primaryIndex]!.first_name, list[primaryIndex]!.last_name]
          .filter(Boolean)
          .join(" ");
        if (full) next.name = full;
      }
      return next;
    });
    setErrors({});
  };

  const changePerson = (index: number, patch: Partial<VendorContact>) => {
    setValues((current) => {
      const list = [...(current.contacts ?? [])];
      list[index] = { ...list[index]!, ...patch };
      return { ...current, contacts: list };
    });
    setErrors({});
  };

  const makePrimary = (index: number) => {
    setValues((current) => ({
      ...current,
      contacts: (current.contacts ?? []).map((p, i) => ({ ...p, is_primary: i === index })),
    }));
  };

  const addPerson = () => {
    setValues((current) => {
      const list = current.contacts ?? [];
      return {
        ...current,
        contacts: [...list, { ...BLANK_CONTACT, is_primary: list.length === 0 }],
      };
    });
  };

  const removePerson = (index: number) => {
    setValues((current) => {
      const next = (current.contacts ?? []).filter((_, i) => i !== index);
      if (next.length > 0 && !next.some((p) => p.is_primary)) {
        next[0] = { ...next[0]!, is_primary: true };
      }
      return { ...current, contacts: next };
    });
  };

  const copyBilling = () => {
    change({
      shipping_attention: values.billing_attention,
      shipping_street1: values.billing_street1,
      shipping_street2: values.billing_street2,
      shipping_city: values.billing_city,
      shipping_state: values.billing_state,
      shipping_zip_code: values.billing_zip_code,
      shipping_country: values.billing_country,
      shipping_phone: values.billing_phone,
    });
  };

  const needsGstin = GSTIN_TREATMENTS.includes(values.gst_treatment as never);

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!allowed || saving) return;

    const nextErrors: Errors = {};
    if (!values.name.trim()) nextErrors.name = "Display name is required.";
    if (needsGstin && !(values.gstin ?? "").trim()) {
      nextErrors.gstin = "GSTIN is required for this GST treatment.";
    }
    const cleanContacts = (values.contacts ?? []).filter(
      (c) =>
        c.first_name.trim() ||
        c.last_name.trim() ||
        c.email.trim() ||
        c.mobile.trim() ||
        c.work_phone.trim(),
    );
    if (cleanContacts.some((c) => !c.first_name.trim())) {
      nextErrors.people = "Every contact person needs a first name.";
    }

    if (Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors);
      if (nextErrors.gstin) setTab("other");
      else if (nextErrors.people) setTab("people");
      return;
    }

    const payload: VendorWritePayload = {
      ...values,
      name: values.name.trim(),
      company_name: (values.company_name ?? "").trim(),
      salutation: primary.salutation,
      first_name: primary.first_name.trim(),
      last_name: primary.last_name.trim(),
      gstin: (values.gstin ?? "").trim().toUpperCase(),
      pan: (values.pan ?? "").trim().toUpperCase(),
      bank_ifsc: (values.bank_ifsc ?? "").trim().toUpperCase(),
      contacts: cleanContacts,
    };

    if (existing) {
      updateVendor.mutate(
        { id: existing.id, payload },
        {
          onSuccess: onSaved,
          onError: (err) => {
            setErrors({ form: apiErrorMessage(err, "Could not update vendor.") });
            bannerRef.current?.focus();
          },
        },
      );
    } else {
      createVendor.mutate(payload, {
        onSuccess: onSaved,
        onError: (err) => {
          setErrors({ form: apiErrorMessage(err, "Could not create vendor.") });
          bannerRef.current?.focus();
        },
      });
    }
  };

  const row = (label: ReactNode, htmlFor: string | undefined, control: ReactNode, err?: string) => (
    <div className={styles.row}>
      <label className={styles.rowLabel} htmlFor={htmlFor}>
        {label}
      </label>
      <div className={styles.rowControl}>
        {control}
        {err && (
          <p className={page.fieldError} role="alert">
            {err}
          </p>
        )}
      </div>
    </div>
  );

  const input = (
    id: string,
    value: string | undefined,
    onChange: (v: string) => void,
    opts?: { placeholder?: string; type?: string; label?: string; error?: string },
  ) => (
    <input
      id={id}
      type={opts?.type ?? "text"}
      aria-label={opts?.label}
      className={page.input}
      value={value ?? ""}
      placeholder={opts?.placeholder}
      aria-invalid={opts?.error ? true : undefined}
      onChange={(e) => onChange(e.target.value)}
    />
  );

  const addressBlock = (prefix: "billing" | "shipping", heading: string) => (
    <div className={styles.addressBlock}>
      <div className={styles.addressHead}>
        <h3 className={styles.addressTitle}>{heading}</h3>
        {prefix === "shipping" && (
          <button type="button" className={styles.copyLink} onClick={copyBilling}>
            Copy billing address
          </button>
        )}
      </div>
      {(
        [
          ["attention", "Attention"],
          ["street1", "Street 1"],
          ["street2", "Street 2"],
          ["city", "City"],
          ["state", "State"],
          ["zip_code", "Pin Code"],
          ["country", "Country"],
          ["phone", "Phone"],
        ] as const
      ).map(([field, label]) => {
        const key = `${prefix}_${field}` as keyof VendorWritePayload;
        const id = `vendor-${prefix}-${field}`;
        return (
          <div key={field} className={styles.row}>
            <label className={styles.rowLabel} htmlFor={id}>
              {label}
            </label>
            <div className={styles.rowControl}>
              {field === "state" ? (
                <input
                  id={id}
                  list="vendor-states"
                  className={page.input}
                  value={String(values[key] ?? "")}
                  onChange={(e) => change({ [key]: e.target.value })}
                />
              ) : (
                input(id, String(values[key] ?? ""), (v) => change({ [key]: v }))
              )}
            </div>
          </div>
        );
      })}
    </div>
  );

  const title = existing ? `Edit ${existing.name}` : "New Vendor";
  const subtitle = existing
    ? "Purchase orders already issued keep the vendor details they were written with."
    : "A supplier for machines, spares, or consumables.";

  const content = (
    <>
      {!allowed && (
        <p className={page.notice}>
          You can view vendors but not {existing ? "edit" : "add"} them.
        </p>
      )}
      {errors.form && (
        <p ref={bannerRef} tabIndex={-1} className={page.banner} role="alert">
          {errors.form}
        </p>
      )}

      <section className={page.card} aria-label="Vendor">
        {row(
          "Primary Contact",
          "vendor-first-name",
          <div className={styles.nameFields}>
            <select
              aria-label="Salutation"
              className={page.select}
              value={primary.salutation}
              onChange={(e) => changePrimary({ salutation: e.target.value })}
            >
              <option value="">Salutation</option>
              {SALUTATIONS.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
            {input("vendor-first-name", primary.first_name, (v) =>
              changePrimary({ first_name: v }), { placeholder: "First Name" },
            )}
            {input("vendor-last-name", primary.last_name, (v) =>
              changePrimary({ last_name: v }), { placeholder: "Last Name", label: "Last name" },
            )}
          </div>,
        )}
        {row(
          "Company Name",
          "vendor-company-name",
          input("vendor-company-name", values.company_name, (v) => change({ company_name: v })),
        )}
        {row(
          <>
            Display Name<span className={page.required}>*</span>
          </>,
          "vendor-name",
          input(
            "vendor-name",
            values.name,
            (v) => {
              setNameTyped(true);
              setValues((current) => ({ ...current, name: v }));
              setErrors({});
            },
            { placeholder: "Select or type to add", error: errors.name },
          ),
          errors.name,
        )}
        {row(
          "Email Address",
          "vendor-email",
          input("vendor-email", values.email, (v) => change({ email: v }), { type: "email" }),
        )}
        {row(
          "Phone",
          "vendor-work-phone",
          <div className={styles.phones}>
            {input("vendor-work-phone", values.work_phone, (v) => change({ work_phone: v }), {
              placeholder: "Work Phone",
            })}
            {input("vendor-mobile", values.mobile, (v) => change({ mobile: v }), {
              placeholder: "Mobile",
              label: "Mobile",
            })}
          </div>,
        )}
      </section>

      <section className={page.card} aria-label="More about the vendor">
        <div className={styles.tabs} role="tablist" aria-label="Vendor sections">
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              id={`vendor-form-tab-${t.id}`}
              aria-selected={tab === t.id}
              aria-controls={`vendor-form-section-${t.id}`}
              className={styles.tab}
              onClick={() => setTab(t.id)}
            >
              {t.id === "people" ? `${t.label} (${String(people.length)})` : t.label}
            </button>
          ))}
        </div>

        <div
          role="tabpanel"
          id={`vendor-form-section-${tab}`}
          aria-labelledby={`vendor-form-tab-${tab}`}
        >
          {tab === "other" && (
            <>
              {row(
                "GST Treatment",
                "vendor-gst-treatment",
                <select
                  id="vendor-gst-treatment"
                  className={page.select}
                  value={values.gst_treatment ?? ""}
                  onChange={(e) => change({ gst_treatment: e.target.value })}
                >
                  <option value="">Not set</option>
                  {Object.entries(GST_TREATMENT_LABEL).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>,
              )}
              {(needsGstin || values.gstin) &&
                row(
                  <>
                    GSTIN / UIN{needsGstin && <span className={page.required}>*</span>}
                  </>,
                  "vendor-gstin",
                  input(
                    "vendor-gstin",
                    values.gstin,
                    (v) => change({ gstin: v.toUpperCase() }),
                    { placeholder: "27AAACA1234A1Z5", error: errors.gstin },
                  ),
                  errors.gstin,
                )}
              {row(
                "Source of Supply",
                "vendor-source-of-supply",
                <select
                  id="vendor-source-of-supply"
                  className={page.select}
                  value={values.source_of_supply ?? ""}
                  onChange={(e) => change({ source_of_supply: e.target.value })}
                >
                  <option value="">Not set</option>
                  {INDIAN_STATES.map((state) => (
                    <option key={state} value={state}>
                      {state}
                    </option>
                  ))}
                </select>,
              )}
              {row(
                "PAN",
                "vendor-pan",
                input("vendor-pan", values.pan, (v) => change({ pan: v.toUpperCase() }), {
                  placeholder: "AAACA1234A",
                }),
              )}
              {row(
                "Credit period (days)",
                "vendor-credit-days",
                <CreditDaysField
                  id="vendor-credit-days"
                  value={values.credit_days ?? null}
                  onChange={(days) => change({ credit_days: days, payment_terms: "" })}
                />,
              )}
              {row(
                "Payment priority",
                "vendor-priority",
                <select
                  id="vendor-priority"
                  className={page.select}
                  value={values.payment_priority ?? "NORMAL"}
                  onChange={(e) =>
                    change({ payment_priority: e.target.value as VendorWritePayload["payment_priority"] })
                  }
                >
                  {Object.entries(PRIORITY_LABEL).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>,
              )}
              {row(
                "Website",
                "vendor-website",
                input("vendor-website", values.website, (v) => change({ website: v })),
              )}
              {row(
                "Notes",
                "vendor-notes",
                <textarea
                  id="vendor-notes"
                  className={page.textarea}
                  rows={2}
                  value={values.notes ?? ""}
                  onChange={(e) => change({ notes: e.target.value })}
                />,
              )}
            </>
          )}

          {tab === "address" && (
            <div className={styles.addresses}>
              {addressBlock("billing", "Billing Address")}
              {addressBlock("shipping", "Shipping Address")}
            </div>
          )}

          {tab === "people" && (
            <div>
              {people.length === 0 && (
                <p className={page.hint}>
                  No contact persons yet. Add one below or type a primary contact above.
                </p>
              )}
              {people.length > 0 && (
                <div className={styles.tableWrap}>
                  <table className={styles.people}>
                    <thead>
                      <tr>
                        <th scope="col">Primary</th>
                        <th scope="col">Salutation</th>
                        {PERSON_FIELDS.map(([key, label]) => (
                          <th key={key} scope="col">
                            {label}
                            {key === "first_name" && "*"}
                          </th>
                        ))}
                        <th scope="col">
                          <span className={styles.visuallyHidden}>Remove</span>
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {people.map((person, index) => (
                        <tr key={person.id ?? `new-${String(index)}`}>
                          <td>
                            <input
                              type="radio"
                              name="vendor-primary"
                              checked={index === primaryIndex}
                              onChange={() => makePrimary(index)}
                            />
                          </td>
                          <td>
                            <select
                              className={page.select}
                              value={person.salutation}
                              onChange={(e) =>
                                changePerson(index, { salutation: e.target.value })
                              }
                            >
                              <option value="">—</option>
                              {SALUTATIONS.map((s) => (
                                <option key={s} value={s}>
                                  {s}
                                </option>
                              ))}
                            </select>
                          </td>
                          {PERSON_FIELDS.map(([key, label]) => (
                            <td key={key}>
                              <input
                                aria-label={`${label} of person ${String(index + 1)}`}
                                className={page.input}
                                value={String(person[key] ?? "")}
                                onChange={(e) => changePerson(index, { [key]: e.target.value })}
                              />
                            </td>
                          ))}
                          <td>
                            <button
                              type="button"
                              className={styles.remove}
                              aria-label="Remove contact"
                              onClick={() => removePerson(index)}
                            >
                              ×
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              {errors.people && (
                <p className={page.fieldError} role="alert">
                  {errors.people}
                </p>
              )}
              <button type="button" className={styles.addRow} onClick={addPerson}>
                + Add Contact Person
              </button>
            </div>
          )}

          {tab === "bank" && (
            <>
              {row(
                "Bank Name",
                "vendor-bank-name",
                input("vendor-bank-name", values.bank_name, (v) => change({ bank_name: v })),
              )}
              {row(
                "Account Holder Name",
                "vendor-bank-acc-name",
                input("vendor-bank-acc-name", values.bank_account_name, (v) =>
                  change({ bank_account_name: v }),
                ),
              )}
              {row(
                "Account Number",
                "vendor-bank-acc-no",
                input("vendor-bank-acc-no", values.bank_account_no, (v) =>
                  change({ bank_account_no: v }),
                ),
              )}
              {row(
                "IFSC",
                "vendor-bank-ifsc",
                input("vendor-bank-ifsc", values.bank_ifsc, (v) =>
                  change({ bank_ifsc: v.toUpperCase() }),
                ),
              )}
            </>
          )}
        </div>
      </section>

      <datalist id="vendor-states">
        {INDIAN_STATES.map((state) => (
          <option key={state} value={state} />
        ))}
      </datalist>
    </>
  );

  const buttons = (
    <>
      <button type="submit" form={formId} className={page.btnPrimary} disabled={saving || !allowed}>
        {saving ? "Saving…" : "Save"}
      </button>
      <button type="button" className={page.btnSecondary} onClick={onCancel} disabled={saving}>
        Cancel
      </button>
    </>
  );

  if (variant === "dialog") {
    return (
      <>
        <div className={dialog.header}>
          <div>
            <h2 className={dialog.title}>{title}</h2>
            <p className={dialog.description}>{subtitle}</p>
          </div>
          <button type="button" className={dialog.closeBtn} onClick={onCancel} aria-label="Close">
            ×
          </button>
        </div>
        <form id={formId} className={dialog.form} onSubmit={handleSubmit} noValidate>
          <div className={`${dialog.body} ${styles.dialogBody}`}>{content}</div>
          <div className={dialog.footer}>{buttons}</div>
        </form>
      </>
    );
  }

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button type="button" className={page.back} onClick={onCancel} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>{title}</h1>
            <p className={page.subtitle}>{subtitle}</p>
          </div>
        </div>
      </header>

      <form id={formId} className={page.body} onSubmit={handleSubmit} noValidate>
        {content}
      </form>

      <footer className={page.footer}>{buttons}</footer>
    </div>
  );
}
