/**
 * Services -> Work Orders -> NEW WORK ORDER / EDIT WORK ORDER, ON ITS OWN PAGE
 * (the owner, 2026-12-02): the big-form format (`formPageStyles`).
 *
 *   Work order         summary, type, priority, description
 *   Customer           PICK ONE THING AND THE REST FILLS: the first asset fills
 *                      the customer, the contact and the address; or pick the
 *                      customer / contact. One made FROM A REQUEST keeps the
 *                      request's customer (its pickers are locked).
 *   When               due date, preferred date and time
 *   Address            where to go
 *   Services & parts   the quote's line table (optional)
 *
 * NO TECHNICIAN here: the person goes on the service appointment. The
 * server's rules are the real ones; this page checks the common mistakes first.
 *
 *   services/work-orders/new?back=…
 *   services/work-orders/<workOrderId>/edit?back=…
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
import type { QuotationItem } from "../../sales/api/types";
import { LineItemsCard } from "../../sales/components/LineItemsCard";
import type {
  PreferredTime,
  RequestAssetChoice,
  RequestPriority,
  RequestType,
} from "../requests/api/requests";
import type { WorkOrder, WorkOrderInput } from "./api/workOrders";
import {
  useCreateWorkOrder,
  useUpdateWorkOrder,
  useWorkOrderAssetChoices,
  useWorkOrderContactChoices,
  useWorkOrderCustomerChoices,
  useWorkOrderItemChoices,
  useWorkOrders,
} from "./hooks/useWorkOrders";
import { PREFERRED_TIME_LABEL, PRIORITY_LABEL, REQUEST_TYPE_LABEL } from "../requests/requestWords";
import { isOpenWorkOrder, workOrderBack, workOrdersPath } from "./workOrderWords";
import styles from "../requests/Requests.module.css";

type Errors = Partial<Record<"summary" | "party" | "lines" | "form", string>>;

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
  work_type: RequestType;
  priority: RequestPriority;
  due_date: string;
  preferred_date: string;
  preferred_time: PreferredTime;
}

function fieldsOf(req: WorkOrder | undefined): Fields {
  if (!req) {
    return {
      ...NO_ADDRESS,
      summary: "",
      description: "",
      work_type: "BREAKDOWN",
      priority: "MEDIUM",
      due_date: "",
      preferred_date: "",
      preferred_time: "ANY",
    };
  }
  return {
    ...req.address,
    summary: req.summary,
    description: req.description,
    work_type: req.work_type,
    priority: req.priority,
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

export function WorkOrderFormScreen() {
  const { membership } = useShellContext();
  const { workOrderId } = useParams<{ workOrderId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const back = workOrderBack(search.get("back"), membership.org_slug);
  const list = workOrdersPath(membership.org_slug);
  const { data: workOrders, isPending } = useWorkOrders();
  const existing = workOrderId ? workOrders?.find((wo) => wo.id === workOrderId) : undefined;

  if (workOrderId && isPending) {
    return <p className={listStyles.missing}>Loading the work order…</p>;
  }
  if (workOrderId && !existing) {
    return (
      <p className={listStyles.missing} role="status">
        That work order does not exist.{" "}
        <Link to={back} className={listStyles.linkButton}>
          Go back
        </Link>
      </p>
    );
  }

  return (
    <WorkOrderForm
      key={workOrderId ?? "new"}
      existing={existing}
      onCancel={() => void navigate(back)}
      // A new work order opens beside the list; an edit goes back where it came from.
      onSaved={(saved) => void navigate(existing ? back : `${list}/${saved.id}`)}
    />
  );
}

function WorkOrderForm({
  existing,
  onCancel,
  onSaved,
}: {
  existing: WorkOrder | undefined;
  onCancel: () => void;
  onSaved: (saved: WorkOrder) => void;
}) {
  const access = useAccess();
  const closed = existing ? !isOpenWorkOrder(existing.status) : false;
  const allowed =
    access.can(existing ? "dms.work_order.update" : "dms.work_order.create") && !closed;
  // Made from a request: its customer is the request's (the server refuses a change).
  const fromRequest = existing?.request ?? null;
  const [fields, setFields] = useState<Fields>(() => fieldsOf(existing));
  const [errors, setErrors] = useState<Errors>({});
  const bannerRef = useRef<HTMLParagraphElement>(null);

  const [assets, setAssets] = useState<PickedAsset[]>(existing?.assets ?? []);
  const [assetTyped, setAssetTyped] = useState("");
  const [customer, setCustomer] = useState<Named | null>(existing?.customer ?? null);
  const [customerTyped, setCustomerTyped] = useState(existing?.customer?.name ?? "");
  const [contact, setContact] = useState<Named | null>(existing?.contact ?? null);
  const [contactTyped, setContactTyped] = useState(existing?.contact?.name ?? "");
  const { data: assetChoices } = useWorkOrderAssetChoices(assetTyped);
  const { data: customers } = useWorkOrderCustomerChoices(customer ? "" : customerTyped);
  const { data: contacts } = useWorkOrderContactChoices(contact ? "" : contactTyped);
  // SERVICES & PARTS (2026-12-02): the quote's line table; none to start with.
  const { data: products } = useWorkOrderItemChoices("");
  const [lines, setLines] = useState<QuotationItem[]>(() =>
    (existing?.items ?? []).map((line) => ({ ...line })),
  );

  const create = useCreateWorkOrder();
  const update = useUpdateWorkOrder();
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
    if (!fields.summary.trim()) found.summary = "A work order needs a summary.";
    if (!customer && !contact && assets.length === 0) {
      found.party = "Pick an asset, or the customer the work is for.";
    }
    if (lines.some((line) => (!line.product_id && !line.description.trim()) || line.quantity < 1)) {
      found.lines = "Every line needs an item or a description, and a quantity of at least 1.";
    }
    if (Object.keys(found).length > 0) {
      setErrors(found);
      return;
    }
    const input: WorkOrderInput = {
      ...fields,
      summary: fields.summary.trim(),
      customer_id: customer?.id ?? null,
      contact_id: contact?.id ?? null,
      asset_ids: assets.map((a) => a.id),
      due_date: fields.due_date || null,
      preferred_date: fields.preferred_date || null,
      items: lines.map((line) => ({
        product_id: line.product_id,
        description: line.description,
        hsn: line.hsn,
        unit: line.unit,
        base_price: line.base_price,
        margin: line.margin,
        gst_rate: line.gst_rate,
        quantity: line.quantity,
      })),
    };
    const onError = (err: unknown) => {
      setErrors({ form: apiErrorMessage(err, "The work order was not saved. Please try again.") });
      requestAnimationFrame(() => bannerRef.current?.scrollIntoView({ block: "start" }));
    };
    if (existing) {
      update.mutate({ workOrderId: existing.id, input }, { onSuccess: onSaved, onError });
    } else {
      create.mutate(input, { onSuccess: onSaved, onError });
    }
  };

  const fieldError = (key: keyof Errors) =>
    errors[key] ? (
      <p id={`wo-${key}-error`} className={page.fieldError} role="alert">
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
              {existing ? `Edit ${existing.wo_no}` : "New Work Order"}
            </h1>
            <p className={page.subtitle}>
              {fromRequest
                ? `Made from request ${fromRequest.request_no}.`
                : "The job to be done. Pick the machine and the rest fills in."}
            </p>
          </div>
        </div>
      </header>

      <form id="work-order-form" className={page.body} onSubmit={handleSubmit} noValidate>
        {!allowed && (
          <p className={page.notice}>
            {closed
              ? "This work order is finished. Reopen or restore it to change it."
              : `You can view work orders but not ${existing ? "edit" : "make"} them.`}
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
            Work order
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
                aria-describedby={errors.summary ? "wo-summary-error" : undefined}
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
                value={fields.work_type}
                onChange={(event) => set("work_type", event.target.value as RequestType)}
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
                <ul className={styles.chips} aria-label="Assets on this work order">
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
                disabled={fromRequest !== null}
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
                disabled={fromRequest !== null}
              />
            </div>
          </div>
          {fieldError("party") ?? (
            <p className={page.hint}>
              {fromRequest
                ? `The customer is request ${fromRequest.request_no}'s.`
                : "Pick the machine and the customer fills in, or pick the customer."}
            </p>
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

        {/* ---- Services & parts: the quote's line table (2026-12-02) ---- */}
        <LineItemsCard
          lines={lines}
          onChange={setLines}
          products={products}
          idPrefix="wo-item"
          title="Services & parts"
        />
        {fieldError("lines")}
      </form>

      <footer className={page.footer}>
        <button
          type="submit"
          form="work-order-form"
          className={page.btnPrimary}
          disabled={saving || !allowed}
        >
          {saving ? "Saving…" : "Save Work Order"}
        </button>
        <button type="button" className={page.btnSecondary} onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </footer>
    </div>
  );
}
