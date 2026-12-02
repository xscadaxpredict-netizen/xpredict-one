/**
 * Services -> Requests -> NEW REQUEST / EDIT REQUEST, ON ITS OWN PAGE (the
 * owner, 2026-12-01): the big-form format (`formPageStyles`). Raised by staff
 * when a customer calls or messages; a customer portal comes later.
 *
 *   Request    summary, type, priority, raised via, description
 *   Customer   PICK ONE THING AND THE REST FILLS (the owner): the first asset
 *              picked fills the customer, the contact and the address; or pick
 *              the customer / contact. More of THAT customer's assets can be added.
 *   When       due date, preferred date and time
 *   Address    where to go: the first asset's, else the customer's shipping one
 *
 * The server's rules are the real ones; this page checks the common mistakes
 * first (a summary, a customer or an asset).
 *
 *   services/requests/new?back=…
 *   services/requests/<requestId>/edit?back=…
 */

import { useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import { apiErrorMessage } from "../../shared/api/errorMessage";
import { SearchPicker } from "../../sales/components/SearchPicker";
import type { Address } from "../../sales/api/types";
import type { CustomerChoice, ContactChoice, Named } from "../assets/api/assets";
import type {
  PreferredTime,
  RaisedVia,
  RequestAssetChoice,
  RequestInput,
  RequestPriority,
  RequestType,
  ServiceRequest,
} from "./api/requests";
import {
  useCreateRequest,
  useRequestAssetChoices,
  useRequestCustomerChoices,
  useRequestContactChoices,
  useRequests,
  useUpdateRequest,
} from "./hooks/useRequests";
import {
  PREFERRED_TIME_LABEL,
  PRIORITY_LABEL,
  RAISED_VIA_LABEL,
  REQUEST_TYPE_LABEL,
  isOpen,
} from "./requestWords";
import { requestBack, requestsPath } from "./requestFormPath";
import styles from "./Requests.module.css";

type Errors = Partial<Record<"summary" | "party" | "form", string>>;

const ADDRESS_FIELDS: { key: keyof Address; label: string; wide?: boolean }[] = [
  { key: "street1", label: "Street 1", wide: true },
  { key: "street2", label: "Street 2", wide: true },
  { key: "city", label: "City" },
  { key: "state", label: "State" },
  { key: "zip_code", label: "Zip Code" },
  { key: "country", label: "Country" },
];

const NO_ADDRESS: Address = {
  street1: "",
  street2: "",
  city: "",
  state: "",
  zip_code: "",
  country: "",
};

interface Fields extends Address {
  summary: string;
  description: string;
  request_type: RequestType;
  priority: RequestPriority;
  raised_via: RaisedVia;
  due_date: string;
  preferred_date: string;
  preferred_time: PreferredTime;
}

function fieldsOf(req: ServiceRequest | undefined): Fields {
  if (!req) {
    return {
      ...NO_ADDRESS,
      summary: "",
      description: "",
      request_type: "BREAKDOWN",
      priority: "MEDIUM",
      raised_via: "PHONE",
      due_date: "",
      preferred_date: "",
      preferred_time: "ANY",
    };
  }
  return {
    ...req.address,
    summary: req.summary,
    description: req.description,
    request_type: req.request_type,
    priority: req.priority,
    raised_via: req.raised_via,
    due_date: req.due_date ?? "",
    preferred_date: req.preferred_date ?? "",
    preferred_time: req.preferred_time,
  };
}

/** The chips under the asset picker: enough to show and send. */
type PickedAsset = Named & { serial_number: string };

const isEmptyAddress = (fields: Address) => ADDRESS_FIELDS.every(({ key }) => !fields[key].trim());

const options = <T extends string>(labels: Record<T, string>) =>
  (Object.keys(labels) as T[]).map((value) => (
    <option key={value} value={value}>
      {labels[value]}
    </option>
  ));

export function RequestFormScreen() {
  const { membership } = useShellContext();
  const { requestId } = useParams<{ requestId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const back = requestBack(search.get("back"), membership.org_slug);
  const list = requestsPath(membership.org_slug);
  const { data: requests, isPending } = useRequests();
  const existing = requestId ? requests?.find((req) => req.id === requestId) : undefined;

  if (requestId && isPending) return <p className={listStyles.missing}>Loading the request…</p>;
  if (requestId && !existing) {
    return (
      <p className={listStyles.missing} role="status">
        That request does not exist.{" "}
        <Link to={back} className={listStyles.linkButton}>
          Go back
        </Link>
      </p>
    );
  }

  return (
    <RequestForm
      key={requestId ?? "new"}
      existing={existing}
      onCancel={() => void navigate(back)}
      // A new request opens beside the list; an edit goes back where it came from.
      onSaved={(saved) => void navigate(existing ? back : `${list}/${saved.id}`)}
    />
  );
}

function RequestForm({
  existing,
  onCancel,
  onSaved,
}: {
  existing: ServiceRequest | undefined;
  onCancel: () => void;
  onSaved: (saved: ServiceRequest) => void;
}) {
  const access = useAccess();
  const closed = existing ? !isOpen(existing.status) : false;
  const allowed =
    access.can(existing ? "dms.request.update" : "dms.request.create") && !closed;
  const [fields, setFields] = useState<Fields>(() => fieldsOf(existing));
  const [errors, setErrors] = useState<Errors>({});
  const bannerRef = useRef<HTMLParagraphElement>(null);

  const [assets, setAssets] = useState<PickedAsset[]>(existing?.assets ?? []);
  const [assetTyped, setAssetTyped] = useState("");
  const [customer, setCustomer] = useState<Named | null>(existing?.customer ?? null);
  const [customerTyped, setCustomerTyped] = useState(existing?.customer?.name ?? "");
  const [contact, setContact] = useState<Named | null>(existing?.contact ?? null);
  const [contactTyped, setContactTyped] = useState(existing?.contact?.name ?? "");
  const { data: assetChoices } = useRequestAssetChoices(assetTyped);
  const { data: customers } = useRequestCustomerChoices(customer ? "" : customerTyped);
  const { data: contacts } = useRequestContactChoices(contact ? "" : contactTyped);

  const create = useCreateRequest();
  const update = useUpdateRequest();
  const saving = create.isPending || update.isPending;

  const set = <K extends keyof Fields>(key: K, value: Fields[K]) => {
    setFields((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined, form: undefined }));
  };

  const fillAddress = (from: Address, always = false) =>
    setFields((current) => (always || isEmptyAddress(current) ? { ...current, ...from } : current));

  /** Does this asset belong to the customer picked so far (or is nobody picked)? */
  const belongs = (choice: RequestAssetChoice) => {
    if (customer) return choice.customer?.id === customer.id;
    if (contact) return !choice.customer && choice.contact?.id === contact.id;
    return true;
  };

  const addAsset = (picked: RequestAssetChoice) => {
    setAssetTyped("");
    if (assets.some((a) => a.id === picked.id)) return;
    setAssets((current) => [...current, picked]);
    // THE FIRST ASSET FILLS THE REST (the owner's "pick one thing").
    if (!customer && !contact) {
      if (picked.customer) {
        setCustomer(picked.customer);
        setCustomerTyped(picked.customer.name);
      }
      if (picked.contact) {
        setContact(picked.contact);
        setContactTyped(picked.contact.name);
      }
    }
    fillAddress(picked.address);
    setErrors((current) => ({ ...current, party: undefined }));
  };

  const pickCustomer = (picked: CustomerChoice) => {
    setCustomer(picked);
    setCustomerTyped(picked.name);
    const attached = contacts?.find((c) => c.id === contact?.id)?.customer;
    if (contact && attached && attached.id !== picked.id) {
      setContact(null);
      setContactTyped("");
    }
    // Assets of another customer do not go with this one.
    setAssets([]);
    fillAddress(picked.shipping_address);
    setErrors((current) => ({ ...current, party: undefined }));
  };

  const pickContact = (picked: ContactChoice) => {
    setContact(picked);
    setContactTyped(picked.name);
    if (picked.customer && picked.customer.id !== customer?.id) {
      setCustomer(picked.customer);
      setCustomerTyped(picked.customer.name);
      setAssets([]);
      const known = customers?.find((c) => c.id === picked.customer?.id);
      if (known) fillAddress(known.shipping_address);
    }
    setErrors((current) => ({ ...current, party: undefined }));
  };

  const contactChoices = customer
    ? contacts?.filter((c) => c.customer?.id === customer.id)
    : contacts;
  const offeredAssets = assetChoices?.filter(
    (choice) => belongs(choice) && !assets.some((a) => a.id === choice.id),
  );
  const firstAssetChoice = assets[0]
    ? assetChoices?.find((choice) => choice.id === assets[0]?.id)
    : undefined;
  const pickedCustomer = customer ? customers?.find((c) => c.id === customer.id) : undefined;

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const found: Errors = {};
    if (!fields.summary.trim()) found.summary = "A request needs a summary.";
    if (!customer && !contact && assets.length === 0) {
      found.party = "Pick an asset, or the customer or contact who asked.";
    }
    if (Object.keys(found).length > 0) {
      setErrors(found);
      return;
    }
    const input: RequestInput = {
      ...fields,
      summary: fields.summary.trim(),
      customer_id: customer?.id ?? null,
      contact_id: contact?.id ?? null,
      asset_ids: assets.map((a) => a.id),
      due_date: fields.due_date || null,
      preferred_date: fields.preferred_date || null,
    };
    const onError = (err: unknown) => {
      setErrors({ form: apiErrorMessage(err, "The request was not saved. Please try again.") });
      requestAnimationFrame(() => bannerRef.current?.scrollIntoView({ block: "start" }));
    };
    if (existing) {
      update.mutate({ requestId: existing.id, input }, { onSuccess: onSaved, onError });
    } else {
      create.mutate(input, { onSuccess: onSaved, onError });
    }
  };

  const fieldError = (key: keyof Errors) =>
    errors[key] ? (
      <p id={`request-${key}-error`} className={page.fieldError} role="alert">
        {errors[key]}
      </p>
    ) : null;

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button type="button" className={page.back} onClick={onCancel} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>
              {existing ? `Edit ${existing.request_no}` : "New Request"}
            </h1>
            <p className={page.subtitle}>
              What the customer asked for. Pick their machine and the rest fills in.
            </p>
          </div>
        </div>
      </header>

      <form id="request-form" className={page.body} onSubmit={handleSubmit} noValidate>
        {!allowed && (
          <p className={page.notice}>
            {closed
              ? "This request is finished. Reopen or restore it to change it."
              : `You can view requests but not ${existing ? "edit" : "raise"} them.`}
          </p>
        )}
        {errors.form && (
          <p ref={bannerRef} className={page.banner} role="alert">
            {errors.form}
          </p>
        )}

        {/* ---- What was asked ---- */}
        <section className={page.card} aria-labelledby="request-card-request">
          <h2 id="request-card-request" className={page.cardTitle}>
            Request
          </h2>
          <div className={page.pair}>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="request-summary">
                Summary<span className={page.required}>*</span>
              </label>
              <input
                id="request-summary"
                className={page.input}
                value={fields.summary}
                placeholder="e.g. RO not producing water"
                aria-invalid={errors.summary ? true : undefined}
                aria-describedby={errors.summary ? "request-summary-error" : undefined}
                onChange={(event) => set("summary", event.target.value)}
              />
              {fieldError("summary")}
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="request-type">
                Type
              </label>
              <select
                id="request-type"
                className={page.select}
                value={fields.request_type}
                onChange={(event) => set("request_type", event.target.value as RequestType)}
              >
                {options(REQUEST_TYPE_LABEL)}
              </select>
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="request-priority">
                Priority
              </label>
              <select
                id="request-priority"
                className={page.select}
                value={fields.priority}
                onChange={(event) => set("priority", event.target.value as RequestPriority)}
              >
                {options(PRIORITY_LABEL)}
              </select>
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="request-raised-via">
                Raised via
              </label>
              <select
                id="request-raised-via"
                className={page.select}
                value={fields.raised_via}
                onChange={(event) => set("raised_via", event.target.value as RaisedVia)}
              >
                {options(RAISED_VIA_LABEL)}
              </select>
            </div>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="request-description">
                Description
              </label>
              <textarea
                id="request-description"
                className={page.textarea}
                rows={3}
                value={fields.description}
                onChange={(event) => set("description", event.target.value)}
              />
            </div>
          </div>
        </section>

        {/* ---- Who asked: pick one thing, the rest fills ---- */}
        <section className={page.card} aria-labelledby="request-card-customer">
          <h2 id="request-card-customer" className={page.cardTitle}>
            Customer
          </h2>
          <div className={page.pair}>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="request-asset">
                Assets
              </label>
              <SearchPicker
                items={offeredAssets}
                value={assetTyped}
                selectedId={null}
                onType={setAssetTyped}
                onPick={addAsset}
                meta={(choice) =>
                  [choice.serial_number, choice.item_name, customer ? "" : (choice.customer?.name ?? choice.contact?.name)]
                    .filter(Boolean)
                    .join(" · ")
                }
                searchText={(choice) =>
                  [choice.serial_number, choice.customer?.name, choice.contact?.name]
                    .filter(Boolean)
                    .join(" ")
                }
                noun={{ one: "asset", many: "assets" }}
                inputId="request-asset"
                emptyHint="Type a serial number or a machine's name: its customer and address fill in."
              />
              {assets.length > 0 && (
                <ul className={styles.chips} aria-label="Assets on this request">
                  {assets.map((asset) => (
                    <li key={asset.id} className={styles.chip}>
                      {[asset.name, asset.serial_number].filter(Boolean).join(" · ")}
                      <button
                        type="button"
                        className={styles.chipRemove}
                        aria-label={`Remove ${asset.name}`}
                        onClick={() => setAssets((current) => current.filter((a) => a.id !== asset.id))}
                      >
                        ×
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="request-customer">
                Company
              </label>
              <SearchPicker
                items={customers}
                value={customerTyped}
                selectedId={customer?.id ?? null}
                onType={(text) => {
                  setCustomerTyped(text);
                  setCustomer(null);
                }}
                onPick={pickCustomer}
                meta={(choice) =>
                  [choice.shipping_address.city, choice.shipping_address.state]
                    .filter(Boolean)
                    .join(", ")
                }
                noun={{ one: "customer", many: "customers" }}
                inputId="request-customer"
              />
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="request-contact">
                Contact
              </label>
              <SearchPicker
                items={contactChoices}
                value={contactTyped}
                selectedId={contact?.id ?? null}
                onType={(text) => {
                  setContactTyped(text);
                  setContact(null);
                }}
                onPick={pickContact}
                meta={(choice) => (customer ? "" : choice.customer.name)}
                searchText={(choice) => choice.customer?.name ?? ""}
                noun={{ one: "contact", many: "contacts" }}
                inputId="request-contact"
              />
            </div>
          </div>
          {fieldError("party") ?? (
            <p className={page.hint}>Pick the machine and the customer fills in, or pick the customer.</p>
          )}
        </section>

        {/* ---- When ---- */}
        <section className={page.card} aria-labelledby="request-card-when">
          <h2 id="request-card-when" className={page.cardTitle}>
            When
          </h2>
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="request-due">
                Due date
              </label>
              <input
                id="request-due"
                type="date"
                className={page.input}
                value={fields.due_date}
                onChange={(event) => set("due_date", event.target.value)}
              />
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="request-preferred-date">
                Preferred date
              </label>
              <input
                id="request-preferred-date"
                type="date"
                className={page.input}
                value={fields.preferred_date}
                onChange={(event) => set("preferred_date", event.target.value)}
              />
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="request-preferred-time">
                Preferred time
              </label>
              <select
                id="request-preferred-time"
                className={page.select}
                value={fields.preferred_time}
                onChange={(event) => set("preferred_time", event.target.value as PreferredTime)}
              >
                {options(PREFERRED_TIME_LABEL)}
              </select>
            </div>
          </div>
        </section>

        {/* ---- Where to go ---- */}
        <section className={page.card} aria-labelledby="request-card-address">
          <h2 id="request-card-address" className={page.cardTitle}>
            Address
          </h2>
          <p className={page.hint}>
            Where to go. Filled from the first asset, else the customer's shipping address.{" "}
            {firstAssetChoice ? (
              <button
                type="button"
                className={styles.linkButton}
                onClick={() => fillAddress(firstAssetChoice.address, true)}
              >
                Use the asset's address
              </button>
            ) : pickedCustomer ? (
              <button
                type="button"
                className={styles.linkButton}
                onClick={() => fillAddress(pickedCustomer.shipping_address, true)}
              >
                Use the customer's shipping address
              </button>
            ) : null}
          </p>
          <div className={page.pair}>
            {ADDRESS_FIELDS.map(({ key, label, wide }) => (
              <div key={key} className={wide ? `${page.field} ${page.fieldWide}` : page.field}>
                <label className={page.label} htmlFor={`request-${key}`}>
                  {label}
                </label>
                <input
                  id={`request-${key}`}
                  className={page.input}
                  value={fields[key]}
                  onChange={(event) => set(key, event.target.value)}
                />
              </div>
            ))}
          </div>
        </section>
      </form>

      <footer className={page.footer}>
        <button
          type="submit"
          form="request-form"
          className={page.btnPrimary}
          disabled={saving || !allowed}
        >
          {saving ? "Saving…" : "Save Request"}
        </button>
        <button type="button" className={page.btnSecondary} onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </footer>
    </div>
  );
}
