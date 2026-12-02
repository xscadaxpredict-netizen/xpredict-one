/**
 * Sales -> Customers -> NEW CUSTOMER / EDIT CUSTOMER, ON ITS OWN PAGE (the
 * owner, 2026-12-01: "I don't want a dialog", from Zoho Inventory's screens).
 * Labels on the left, as Zoho's:
 *
 *   always shown     Customer Type, Primary Contact (salutation, first name, last
 *                    name), Company Name, DISPLAY NAME (required; it follows the
 *                    company or the person until somebody types it), Email
 *                    Address, Phone (work phone, mobile)
 *   Other Details    GST treatment, GSTIN (for a registered or SEZ customer),
 *                    place of supply, PAN, payment terms, website
 *   Address          billing and shipping, each with attention and phone;
 *                    "Copy billing address"
 *   Contact Persons  the whole list; one is the primary (the one above)
 *
 * Left out until decided: customer language, currency (INR), portal access,
 * documents, custom fields, reporting tags, remarks, the GST-portal prefill.
 *
 * One display name per territory: a taken name comes back as 409
 * `customer_name_taken` and is shown on that field. Editing changes the
 * customer only -- enquiries, quotes and orders keep what they were written
 * with, and documents keep the payment terms they were made with.
 *
 *   sales/customers/new?back=…[&name=…][&pick=1]
 *   sales/customers/<customerId>/edit?back=…
 */

import { useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import { formPageStyles as page, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import { apiErrorMessage } from "../../shared/api/errorMessage";
import {
  useCreateCustomer,
  useCustomerDirectory,
  useUpdateCustomer,
} from "../hooks/useCustomerDirectory";
import type { ContactPersonInput, CustomerInput, CustomerRecord } from "../api/customers";
import type { CustomerAddress, CustomerType, GstTreatment, PaymentTerms } from "../api/types";
import {
  CUSTOMER_TYPE_LABEL,
  GSTIN_TREATMENTS,
  GST_TREATMENT_LABEL,
  INDIAN_STATES,
  PAYMENT_TERMS_LABEL,
  SALUTATIONS,
} from "../components/customerWords";
import { customerBack, customersPath, withPickedCustomer } from "../customerFormPath";
import styles from "./CustomerForm.module.css";

type Tab = "other" | "address" | "people";
type AddressKind = "billing_address" | "shipping_address";
type Errors = Partial<Record<"name" | "gstin" | "people" | "form", string>>;

const TABS: { id: Tab; label: string }[] = [
  { id: "other", label: "Other Details" },
  { id: "address", label: "Address" },
  { id: "people", label: "Contact Persons" },
];

const BLANK_ADDRESS: CustomerAddress = {
  attention: "",
  street1: "",
  street2: "",
  city: "",
  state: "",
  zip_code: "",
  country: "",
  phone: "",
};

/** The block's parts in the order the page shows them (Zoho's). */
const ADDRESS_LABELS: [keyof CustomerAddress, string][] = [
  ["attention", "Attention"],
  ["street1", "Street 1"],
  ["street2", "Street 2"],
  ["city", "City"],
  ["state", "State"],
  ["zip_code", "Pin Code"],
  ["country", "Country"],
  ["phone", "Phone"],
];

const PERSON_FIELDS: [keyof ContactPersonInput, string][] = [
  ["first_name", "First name"],
  ["last_name", "Last name"],
  ["email", "Email"],
  ["work_phone", "Work phone"],
  ["mobile", "Mobile"],
  ["designation", "Designation"],
  ["department", "Department"],
];

const BLANK_PERSON: ContactPersonInput = {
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

function inputOf(existing: CustomerRecord | undefined, initialName = ""): CustomerInput {
  if (!existing) {
    return {
      customer_type: "BUSINESS",
      name: initialName,
      company_name: "",
      email: "",
      work_phone: "",
      mobile: "",
      gst_treatment: "",
      gstin: "",
      place_of_supply: "",
      pan: "",
      payment_terms: "",
      website: "",
      billing_address: BLANK_ADDRESS,
      shipping_address: BLANK_ADDRESS,
      contact_persons: [],
    };
  }
  return {
    customer_type: existing.customer_type,
    name: existing.name,
    company_name: existing.company_name,
    email: existing.email,
    work_phone: existing.work_phone,
    mobile: existing.mobile,
    gst_treatment: existing.gst_treatment,
    gstin: existing.gstin,
    place_of_supply: existing.place_of_supply,
    pan: existing.pan,
    payment_terms: existing.payment_terms,
    website: existing.website,
    billing_address: { ...BLANK_ADDRESS, ...existing.billing_address },
    shipping_address: { ...BLANK_ADDRESS, ...existing.shipping_address },
    contact_persons: existing.contacts.map((person) => ({
      id: person.id,
      salutation: person.salutation,
      first_name: person.first_name,
      last_name: person.last_name,
      email: person.email,
      work_phone: person.work_phone,
      mobile: person.mobile,
      designation: person.designation,
      department: person.department,
      is_primary: person.is_primary,
    })),
  };
}

const fullName = (person: ContactPersonInput | undefined) =>
  person
    ? [person.salutation, person.first_name, person.last_name].filter(Boolean).join(" ")
    : "";

export function CustomerFormScreen() {
  const { membership } = useShellContext();
  const { customerId } = useParams<{ customerId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const back = customerBack(search.get("back"), membership.org_slug);
  const list = customersPath(membership.org_slug);
  const pickAfter = search.get("pick") === "1";
  const { data: customers, isPending } = useCustomerDirectory();
  const existing = customerId ? customers?.find((c) => c.id === customerId) : undefined;

  if (customerId && isPending) return <p className={listStyles.missing}>Loading the customer…</p>;
  if (customerId && !existing) {
    return (
      <p className={listStyles.missing} role="status">
        That customer does not exist.{" "}
        <Link to={back} className={listStyles.linkButton}>
          Go back
        </Link>
      </p>
    );
  }

  return (
    <CustomerForm
      key={customerId ?? "new"}
      existing={existing}
      initialName={search.get("name") ?? ""}
      onCancel={() => void navigate(back)}
      onSaved={(saved) => {
        // Asked for by the enquiry form: back there, with the customer picked.
        if (pickAfter) void navigate(withPickedCustomer(back, saved.id));
        // An edit goes back where it came from; a new one opens beside the list.
        else void navigate(existing ? back : `${list}/${saved.id}`);
      }}
    />
  );
}

function CustomerForm({
  existing,
  initialName,
  onCancel,
  onSaved,
}: {
  existing: CustomerRecord | undefined;
  initialName: string;
  onCancel: () => void;
  onSaved: (saved: CustomerRecord) => void;
}) {
  const access = useAccess();
  const allowed = access.can(existing ? "dms.customer.update" : "dms.customer.create");
  const [values, setValues] = useState<CustomerInput>(() => inputOf(existing, initialName));
  // The display name follows the company / person until somebody types it.
  const [nameTyped, setNameTyped] = useState(Boolean(existing || initialName));
  const [tab, setTab] = useState<Tab>("other");
  const [errors, setErrors] = useState<Errors>({});
  const bannerRef = useRef<HTMLParagraphElement>(null);
  const create = useCreateCustomer();
  const update = useUpdateCustomer();
  const saving = create.isPending || update.isPending;

  const people = values.contact_persons;
  const primaryIndex = Math.max(
    0,
    people.findIndex((person) => person.is_primary),
  );
  const primary = people[primaryIndex];
  const isBusiness = values.customer_type === "BUSINESS";
  const needsGstin = GSTIN_TREATMENTS.includes(values.gst_treatment);

  /** The display name it would take: the company's, else the primary person's. */
  const suggestedName = (next: CustomerInput) => {
    const person = next.contact_persons.find((p) => p.is_primary) ?? next.contact_persons[0];
    return (next.customer_type === "BUSINESS" && next.company_name.trim()) || fullName(person);
  };

  /** Names offered for the display name, Zoho's way: the company, the person, both. */
  const nameChoices = [
    ...new Set(
      [
        values.company_name.trim(),
        fullName(primary),
        [primary?.first_name, primary?.last_name].filter(Boolean).join(" "),
      ].filter(Boolean),
    ),
  ];

  const change = (patch: Partial<CustomerInput>) =>
    setValues((current) => {
      const next = { ...current, ...patch };
      return nameTyped ? next : { ...next, name: suggestedName(next) };
    });

  /** Edit the primary person (made when the first name field is first typed in). */
  const changePrimary = (patch: Partial<ContactPersonInput>) => {
    const list = people.length ? [...people] : [{ ...BLANK_PERSON, is_primary: true }];
    const index = people.length ? primaryIndex : 0;
    list[index] = { ...list[index]!, ...patch };
    change({ contact_persons: list });
  };

  const changePerson = (index: number, patch: Partial<ContactPersonInput>) =>
    change({
      contact_persons: people.map((person, i) => (i === index ? { ...person, ...patch } : person)),
    });

  const makePrimary = (index: number) =>
    change({ contact_persons: people.map((person, i) => ({ ...person, is_primary: i === index })) });

  const removePerson = (index: number) => {
    const list = people.filter((_, i) => i !== index);
    if (list.length && !list.some((person) => person.is_primary)) list[0]!.is_primary = true;
    change({ contact_persons: list });
  };

  const setPart = (kind: AddressKind, part: keyof CustomerAddress, value: string) =>
    change({ [kind]: { ...values[kind], [part]: value } });

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const found: Errors = {};
    if (!values.name.trim()) found.name = "A customer needs a display name.";
    if (needsGstin && !values.gstin.trim()) {
      found.gstin = "A registered or SEZ customer needs its GSTIN.";
    }
    if (people.some((person) => !person.first_name.trim())) {
      found.people = "Every contact person needs a first name.";
    }
    if (Object.keys(found).length) {
      setErrors(found);
      if (found.gstin) setTab("other");
      else if (found.people) setTab("people");
      return;
    }
    const body: CustomerInput = {
      ...values,
      company_name: isBusiness ? values.company_name : "",
    };
    const onError = (err: unknown) => {
      if (asProblem(err).code === "customer_name_taken") {
        setErrors({ name: apiErrorMessage(err, "That display name is taken.") });
        return;
      }
      setErrors({ form: apiErrorMessage(err, "The customer was not saved. Please try again.") });
      requestAnimationFrame(() => bannerRef.current?.scrollIntoView({ block: "start" }));
    };
    if (existing) {
      update.mutate({ customerId: existing.id, body }, { onSuccess: onSaved, onError });
    } else {
      create.mutate(body, { onSuccess: onSaved, onError });
    }
  };

  /** A row of the page: the label on the left, the field(s) on the right (Zoho's). */
  const row = (label: ReactNode, htmlFor: string | undefined, field: ReactNode, error?: string) => (
    <div className={styles.row}>
      {htmlFor ? (
        <label className={styles.rowLabel} htmlFor={htmlFor}>
          {label}
        </label>
      ) : (
        <span className={styles.rowLabel}>{label}</span>
      )}
      <div className={styles.rowField}>
        {field}
        {error && (
          <p id={`${htmlFor ?? "row"}-error`} className={page.fieldError} role="alert">
            {error}
          </p>
        )}
      </div>
    </div>
  );

  const input = (
    id: string,
    value: string,
    onChange: (value: string) => void,
    extra: { type?: string; placeholder?: string; error?: string; label?: string } = {},
  ) => (
    <input
      id={id}
      type={extra.type ?? "text"}
      className={page.input}
      value={value}
      placeholder={extra.placeholder}
      aria-label={extra.label}
      aria-invalid={extra.error ? true : undefined}
      aria-describedby={extra.error ? `${id}-error` : undefined}
      onChange={(event) => onChange(event.target.value)}
    />
  );

  const addressBlock = (kind: AddressKind, title: string) => (
    <fieldset className={styles.addressBlock}>
      <legend className={styles.blockTitle}>
        {title}
        {kind === "shipping_address" && (
          <button
            type="button"
            className={styles.linkButton}
            onClick={() => change({ shipping_address: { ...values.billing_address } })}
          >
            Copy billing address
          </button>
        )}
      </legend>
      {ADDRESS_LABELS.map(([part, label]) =>
        row(
          label,
          `customer-${kind}-${part}`,
          <input
            id={`customer-${kind}-${part}`}
            className={page.input}
            list={part === "state" ? "customer-states" : undefined}
            value={values[kind][part]}
            onChange={(event) => setPart(kind, part, event.target.value)}
          />,
        ),
      )}
    </fieldset>
  );

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button type="button" className={page.back} onClick={onCancel} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>{existing ? `Edit ${existing.name}` : "New Customer"}</h1>
            <p className={page.subtitle}>
              {existing
                ? "Enquiries, quotes and orders already written keep the details they had."
                : "A business or an individual, with the people you talk to."}
            </p>
          </div>
        </div>
      </header>

      <form id="customer-form" className={page.body} onSubmit={handleSubmit} noValidate>
        {!allowed && (
          <p className={page.notice}>
            You can view customers but not {existing ? "edit" : "add"} them.
          </p>
        )}
        {errors.form && (
          <p ref={bannerRef} className={page.banner} role="alert">
            {errors.form}
          </p>
        )}

        <section className={page.card} aria-label="Customer">
          {row(
            "Customer Type",
            undefined,
            <div className={styles.radios} role="radiogroup" aria-label="Customer Type">
              {(Object.keys(CUSTOMER_TYPE_LABEL) as CustomerType[]).map((type) => (
                <label key={type} className={styles.radio}>
                  <input
                    type="radio"
                    name="customer-type"
                    checked={values.customer_type === type}
                    onChange={() => change({ customer_type: type })}
                  />
                  {CUSTOMER_TYPE_LABEL[type]}
                </label>
              ))}
            </div>,
          )}
          {row(
            "Primary Contact",
            "customer-first-name",
            <div className={styles.nameFields}>
              <select
                aria-label="Salutation"
                className={page.select}
                value={primary?.salutation ?? ""}
                onChange={(event) => changePrimary({ salutation: event.target.value })}
              >
                <option value="">Salutation</option>
                {SALUTATIONS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
              {input("customer-first-name", primary?.first_name ?? "", (v) =>
                changePrimary({ first_name: v }), { placeholder: "First Name" },
              )}
              {input("customer-last-name", primary?.last_name ?? "", (v) =>
                changePrimary({ last_name: v }), { placeholder: "Last Name", label: "Last name" },
              )}
            </div>,
          )}
          {isBusiness &&
            row(
              "Company Name",
              "customer-company-name",
              input("customer-company-name", values.company_name, (v) =>
                change({ company_name: v }),
              ),
            )}
          {row(
            <>
              Display Name<span className={page.required}>*</span>
            </>,
            "customer-name",
            <>
              {input(
                "customer-name",
                values.name,
                (v) => {
                  setNameTyped(true);
                  setValues((current) => ({ ...current, name: v }));
                  setErrors({});
                },
                { placeholder: "Select or type to add", error: errors.name },
              )}
              {nameChoices.length > 0 && (
                <div className={styles.suggestions} aria-label="Display name suggestions">
                  {nameChoices.map((choice) => (
                    <button
                      key={choice}
                      type="button"
                      className={styles.suggestion}
                      onClick={() => {
                        setNameTyped(true);
                        setValues((current) => ({ ...current, name: choice }));
                        setErrors({});
                      }}
                    >
                      {choice}
                    </button>
                  ))}
                </div>
              )}
            </>,
            errors.name,
          )}
          {row(
            "Email Address",
            "customer-email",
            input("customer-email", values.email, (v) => change({ email: v }), { type: "email" }),
          )}
          {row(
            "Phone",
            "customer-work-phone",
            <div className={styles.phones}>
              {input("customer-work-phone", values.work_phone, (v) => change({ work_phone: v }), {
                placeholder: "Work Phone",
              })}
              {input("customer-mobile", values.mobile, (v) => change({ mobile: v }), {
                placeholder: "Mobile",
                label: "Mobile",
              })}
            </div>,
          )}
        </section>

        <section className={page.card} aria-label="More about the customer">
          <div className={styles.tabs} role="tablist" aria-label="Customer sections">
            {TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                role="tab"
                id={`customer-tab-${t.id}`}
                aria-selected={tab === t.id}
                aria-controls={`customer-section-${t.id}`}
                className={styles.tab}
                onClick={() => setTab(t.id)}
              >
                {t.id === "people" ? `${t.label} (${String(people.length)})` : t.label}
              </button>
            ))}
          </div>

          <div role="tabpanel" id={`customer-section-${tab}`} aria-labelledby={`customer-tab-${tab}`}>
            {tab === "other" && (
              <>
                {row(
                  "GST Treatment",
                  "customer-gst-treatment",
                  <select
                    id="customer-gst-treatment"
                    className={page.select}
                    value={values.gst_treatment}
                    onChange={(event) =>
                      change({ gst_treatment: event.target.value as GstTreatment })
                    }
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
                    "customer-gstin",
                    input(
                      "customer-gstin",
                      values.gstin,
                      (v) => {
                        change({ gstin: v.toUpperCase() });
                        setErrors({});
                      },
                      { placeholder: "29AABCU9603R1ZJ", error: errors.gstin },
                    ),
                    errors.gstin,
                  )}
                {row(
                  "Place of Supply",
                  "customer-place-of-supply",
                  <select
                    id="customer-place-of-supply"
                    className={page.select}
                    value={values.place_of_supply}
                    onChange={(event) => change({ place_of_supply: event.target.value })}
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
                  "customer-pan",
                  input("customer-pan", values.pan, (v) => change({ pan: v.toUpperCase() }), {
                    placeholder: "AABCU9603R",
                  }),
                )}
                {row(
                  "Payment Terms",
                  "customer-payment-terms",
                  <>
                    <select
                      id="customer-payment-terms"
                      className={page.select}
                      value={values.payment_terms}
                      onChange={(event) =>
                        change({ payment_terms: event.target.value as PaymentTerms })
                      }
                    >
                      <option value="">Not set</option>
                      {Object.entries(PAYMENT_TERMS_LABEL).map(([value, label]) => (
                        <option key={value} value={value}>
                          {label}
                        </option>
                      ))}
                    </select>
                    <p className={page.hint}>
                      Copied into each sales order and invoice when it is made; changing it there
                      changes that document only.
                    </p>
                  </>,
                )}
                {row(
                  "Website",
                  "customer-website",
                  input("customer-website", values.website, (v) => change({ website: v })),
                )}
              </>
            )}

            {tab === "address" && (
              <div className={styles.addresses}>
                {addressBlock("billing_address", "Billing Address")}
                {addressBlock("shipping_address", "Shipping Address")}
              </div>
            )}

            {tab === "people" && (
              <>
                {people.length === 0 && (
                  <p className={page.hint}>
                    No contact persons yet. The primary contact above is the first.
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
                                name="customer-primary"
                                aria-label={`Make ${fullName(person) || "this person"} the primary`}
                                checked={index === primaryIndex}
                                onChange={() => makePrimary(index)}
                              />
                            </td>
                            <td>
                              <select
                                aria-label={`Salutation of person ${String(index + 1)}`}
                                className={page.select}
                                value={person.salutation}
                                onChange={(event) =>
                                  changePerson(index, { salutation: event.target.value })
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
                                  onChange={(event) =>
                                    changePerson(index, { [key]: event.target.value })
                                  }
                                />
                              </td>
                            ))}
                            <td>
                              <button
                                type="button"
                                className={styles.remove}
                                aria-label={`Remove ${fullName(person) || "this person"}`}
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
                <button
                  type="button"
                  className={page.btnSecondary}
                  onClick={() =>
                    change({
                      contact_persons: [
                        ...people,
                        { ...BLANK_PERSON, is_primary: people.length === 0 },
                      ],
                    })
                  }
                >
                  + Add contact person
                </button>
              </>
            )}
          </div>
        </section>

        <datalist id="customer-states">
          {INDIAN_STATES.map((state) => (
            <option key={state} value={state} />
          ))}
        </datalist>
      </form>

      <footer className={page.footer}>
        <button
          type="submit"
          form="customer-form"
          className={page.btnPrimary}
          disabled={saving || !allowed}
        >
          {saving ? "Saving…" : "Save"}
        </button>
        <button type="button" className={page.btnSecondary} onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </footer>
    </div>
  );
}
