/**
 * Services -> Assets -> NEW ASSET / EDIT ASSET, ON ITS OWN PAGE (the owner,
 * 2026-12-01): the big-form format (`formPageStyles`) --
 *
 *   Asset      name, item (which product it is), serial number, status,
 *              installed on, warranty until
 *   Customer   customer and / or contact (search-and-pick); a contact attached
 *              to a customer brings that customer
 *   Address    where the machine stands: filled from the customer's shipping
 *              address when a customer is picked and the address is empty
 *   Notes
 *
 * The server's rules are the real ones (goods items only, unique serial
 * number, a customer or a contact, warranty not before installation); this
 * page checks the same before sending, so the common mistakes are caught here.
 *
 *   services/assets/new?back=…
 *   services/assets/<assetId>/edit?back=…
 */

import { useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { asProblem, useOrgQueryClient } from "@xpredict/api-client";
import { formPageStyles as page, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import { apiErrorMessage } from "../../shared/api/errorMessage";
import { CustomerFormDialog } from "../../sales/components/CustomerFormDialog";
import { SearchPicker } from "../../sales/components/SearchPicker";
import type { Address } from "../../sales/api/types";
import type {
  Asset,
  AssetInput,
  AssetStatus,
  CustomerChoice,
  ContactChoice,
  ItemChoice,
  Named,
} from "./api/assets";
import {
  useAssets,
  useCustomerChoices,
  useContactChoices,
  useCreateAsset,
  useItemChoices,
  useUpdateAsset,
} from "./hooks/useAssets";
import { ASSET_STATUS_LABEL } from "./assetWords";
import { assetBack, assetsPath } from "./assetFormPath";
import styles from "./Assets.module.css";

type Errors = Partial<
  Record<"name" | "item" | "serial_number" | "party" | "warranty_expires_on" | "form", string>
>;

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
  name: string;
  serial_number: string;
  installed_on: string;
  warranty_expires_on: string;
  status: AssetStatus;
  notes: string;
}

function fieldsOf(asset: Asset | undefined): Fields {
  if (!asset) {
    return {
      ...NO_ADDRESS,
      name: "",
      serial_number: "",
      installed_on: "",
      warranty_expires_on: "",
      status: "ACTIVE",
      notes: "",
    };
  }
  return {
    ...asset.address,
    name: asset.name,
    serial_number: asset.serial_number ?? "",
    installed_on: asset.installed_on ?? "",
    warranty_expires_on: asset.warranty_expires_on ?? "",
    status: asset.status,
    notes: asset.notes,
  };
}

const isEmptyAddress = (fields: Address) =>
  ADDRESS_FIELDS.every(({ key }) => !fields[key].trim());

export function AssetFormScreen() {
  const { membership } = useShellContext();
  const { assetId } = useParams<{ assetId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const back = assetBack(search.get("back"), membership.org_slug);
  const list = assetsPath(membership.org_slug);
  const { data: assets, isPending } = useAssets();
  const existing = assetId ? assets?.find((asset) => asset.id === assetId) : undefined;

  if (assetId && isPending) return <p className={listStyles.missing}>Loading the asset…</p>;
  if (assetId && !existing) {
    return (
      <p className={listStyles.missing} role="status">
        That asset does not exist.{" "}
        <Link to={back} className={listStyles.linkButton}>
          Go back
        </Link>
      </p>
    );
  }

  return (
    <AssetForm
      key={assetId ?? "new"}
      existing={existing}
      onCancel={() => void navigate(back)}
      // A new asset opens beside the list; an edit goes back where it came from.
      onSaved={(saved) => void navigate(existing ? back : `${list}/${saved.id}`)}
    />
  );
}

function AssetForm({
  existing,
  onCancel,
  onSaved,
}: {
  existing: Asset | undefined;
  onCancel: () => void;
  onSaved: (saved: Asset) => void;
}) {
  const access = useAccess();
  // + ADD NEW CUSTOMER (the owner, 2026-12-03): the New Customer dialog, as on
  // a quote; the saved customer is picked here.
  const [newCustomerName, setNewCustomerName] = useState<string | null>(null);
  const orgQuery = useOrgQueryClient();
  const allowed = access.can(existing ? "dms.asset.update" : "dms.asset.create");
  const [fields, setFields] = useState<Fields>(() => fieldsOf(existing));
  const [errors, setErrors] = useState<Errors>({});
  const bannerRef = useRef<HTMLParagraphElement>(null);

  // THE THREE PICKERS: what is picked, and what is typed while searching.
  const [item, setItem] = useState<Named | null>(existing?.item ?? null);
  const [itemTyped, setItemTyped] = useState(existing?.item.name ?? "");
  const [customer, setCustomer] = useState<Named | null>(existing?.customer ?? null);
  const [customerTyped, setCustomerTyped] = useState(existing?.customer?.name ?? "");
  const [contact, setContact] = useState<Named | null>(existing?.contact ?? null);
  const [contactTyped, setContactTyped] = useState(existing?.contact?.name ?? "");
  const { data: items } = useItemChoices(item ? "" : itemTyped);
  const { data: customers } = useCustomerChoices(customer ? "" : customerTyped);
  const { data: contacts } = useContactChoices(contact ? "" : contactTyped);

  const create = useCreateAsset();
  const update = useUpdateAsset();
  const saving = create.isPending || update.isPending;

  const set = <K extends keyof Fields>(key: K, value: Fields[K]) => {
    setFields((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined, form: undefined }));
  };

  /** Fill the address from a customer's shipping address -- only an empty one, unless asked. */
  const fillAddress = (from: Address, always = false) =>
    setFields((current) =>
      always || isEmptyAddress(current) ? { ...current, ...from } : current,
    );

  const pickItem = (picked: ItemChoice) => {
    setItem(picked);
    setItemTyped(picked.name);
    setErrors((current) => ({ ...current, item: undefined }));
  };

  const pickCustomer = (picked: CustomerChoice) => {
    setCustomer(picked);
    setCustomerTyped(picked.name);
    // A contact attached to another customer does not go with this one.
    const attached = contacts?.find((c) => c.id === contact?.id)?.customer;
    if (contact && attached && attached.id !== picked.id) {
      setContact(null);
      setContactTyped("");
    }
    fillAddress(picked.shipping_address);
    setErrors((current) => ({ ...current, party: undefined }));
  };

  const pickContact = (picked: ContactChoice) => {
    setContact(picked);
    setContactTyped(picked.name);
    // A contact attached to a customer brings that customer (the server's rule too).
    if (picked.customer && picked.customer.id !== customer?.id) {
      setCustomer(picked.customer);
      setCustomerTyped(picked.customer.name);
      const known = customers?.find((c) => c.id === picked.customer?.id);
      if (known) fillAddress(known.shipping_address);
    }
    setErrors((current) => ({ ...current, party: undefined }));
  };

  // THE CONTACT'S CHOICES: the picked customer's contacts, else anybody.
  const contactChoices = customer
    ? contacts?.filter((c) => c.customer?.id === customer.id)
    : contacts;
  const pickedCustomer = customer ? customers?.find((c) => c.id === customer.id) : undefined;

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const found: Errors = {};
    if (!fields.name.trim()) found.name = "An asset needs a name.";
    if (!item) found.item = "Pick the item this asset is.";
    if (!customer) found.party = "Pick the customer it belongs to.";
    if (
      fields.installed_on &&
      fields.warranty_expires_on &&
      fields.warranty_expires_on < fields.installed_on
    ) {
      found.warranty_expires_on = "The warranty cannot end before the asset was installed.";
    }
    if (Object.keys(found).length > 0) {
      setErrors(found);
      return;
    }
    const input: AssetInput = {
      ...fields,
      name: fields.name.trim(),
      item_id: item?.id ?? null,
      customer_id: customer?.id ?? null,
      contact_id: contact?.id ?? null,
      installed_on: fields.installed_on || null,
      warranty_expires_on: fields.warranty_expires_on || null,
    };
    const onError = (err: unknown) => {
      if (asProblem(err).code === "asset_serial_taken") {
        setErrors({ serial_number: apiErrorMessage(err, "That serial number is taken.") });
        return;
      }
      setErrors({ form: apiErrorMessage(err, "The asset was not saved. Please try again.") });
      requestAnimationFrame(() => bannerRef.current?.scrollIntoView({ block: "start" }));
    };
    if (existing) {
      update.mutate({ assetId: existing.id, input }, { onSuccess: onSaved, onError });
    } else {
      create.mutate(input, { onSuccess: onSaved, onError });
    }
  };

  const fieldError = (key: keyof Errors) =>
    errors[key] ? (
      <p id={`asset-${key}-error`} className={page.fieldError} role="alert">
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
            <h1 className={page.title}>{existing ? "Edit Asset" : "New Asset"}</h1>
            <p className={page.subtitle}>One installed machine: which item it is, whose, and where.</p>
          </div>
        </div>
      </header>

      <form id="asset-form" className={page.body} onSubmit={handleSubmit} noValidate>
        {!allowed && (
          <p className={page.notice}>
            You can view assets but not {existing ? "edit" : "add"} them.
          </p>
        )}
        {errors.form && (
          <p ref={bannerRef} className={page.banner} role="alert">
            {errors.form}
          </p>
        )}

        {/* ---- The asset ---- */}
        <section className={page.card} aria-labelledby="asset-card-asset">
          <h2 id="asset-card-asset" className={page.cardTitle}>
            Asset
          </h2>
          <div className={page.pair}>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="asset-name">
                Asset name<span className={page.required}>*</span>
              </label>
              <input
                id="asset-name"
                className={page.input}
                value={fields.name}
                placeholder="e.g. Narang RO – Peenya"
                aria-invalid={errors.name ? true : undefined}
                aria-describedby={errors.name ? "asset-name-error" : undefined}
                onChange={(event) => set("name", event.target.value)}
              />
              {fieldError("name")}
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="asset-item">
                Item<span className={page.required}>*</span>
              </label>
              <SearchPicker
                items={items}
                value={itemTyped}
                selectedId={item?.id ?? null}
                onType={(text) => {
                  setItemTyped(text);
                  setItem(null);
                }}
                onPick={pickItem}
                meta={(choice) => [choice.item_code, choice.unit].filter(Boolean).join(" · ")}
                searchText={(choice) => choice.item_code}
                noun={{ one: "item", many: "items" }}
                inputId="asset-item"
                emptyHint="Which product this machine is. Goods items only."
              />
              {fieldError("item")}
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="asset-serial">
                Serial number
              </label>
              <input
                id="asset-serial"
                className={page.input}
                value={fields.serial_number}
                aria-invalid={errors.serial_number ? true : undefined}
                aria-describedby={
                  errors.serial_number ? "asset-serial_number-error" : "asset-serial-hint"
                }
                onChange={(event) => set("serial_number", event.target.value)}
              />
              {fieldError("serial_number") ?? (
                <p id="asset-serial-hint" className={page.hint}>
                  Optional. No two assets may share one.
                </p>
              )}
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="asset-installed">
                Installed on
              </label>
              <input
                id="asset-installed"
                type="date"
                className={page.input}
                value={fields.installed_on}
                onChange={(event) => set("installed_on", event.target.value)}
              />
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="asset-warranty">
                Warranty until
              </label>
              <input
                id="asset-warranty"
                type="date"
                className={page.input}
                value={fields.warranty_expires_on}
                min={fields.installed_on || undefined}
                aria-invalid={errors.warranty_expires_on ? true : undefined}
                aria-describedby={
                  errors.warranty_expires_on ? "asset-warranty_expires_on-error" : undefined
                }
                onChange={(event) => set("warranty_expires_on", event.target.value)}
              />
              {fieldError("warranty_expires_on")}
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="asset-status">
                Status
              </label>
              <select
                id="asset-status"
                className={page.select}
                value={fields.status}
                onChange={(event) => set("status", event.target.value as AssetStatus)}
              >
                {(Object.keys(ASSET_STATUS_LABEL) as AssetStatus[]).map((value) => (
                  <option key={value} value={value}>
                    {ASSET_STATUS_LABEL[value]}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </section>

        {/* ---- Whose it is ---- */}
        <section className={page.card} aria-labelledby="asset-card-customer">
          <h2 id="asset-card-customer" className={page.cardTitle}>
            Customer
          </h2>
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="asset-customer">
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
                inputId="asset-customer"
                onAddNew={
                  access.can("dms.customer.create") ? (name) => setNewCustomerName(name) : undefined
                }
              />
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="asset-contact">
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
                inputId="asset-contact"
                emptyHint={customer ? "Optional: one of the customer's contacts." : undefined}
              />
            </div>
          </div>
          {fieldError("party") ?? (
            <p className={page.hint}>The customer, and maybe one of its contact persons.</p>
          )}
        </section>

        {/* ---- Where it stands ---- */}
        <section className={page.card} aria-labelledby="asset-card-address">
          <h2 id="asset-card-address" className={page.cardTitle}>
            Address
          </h2>
          <p className={page.hint}>
            Where the machine stands. Filled from the customer's shipping address; change it if
            the machine is somewhere else.{" "}
            {pickedCustomer && (
              <button
                type="button"
                className={styles.linkButton}
                onClick={() => fillAddress(pickedCustomer.shipping_address, true)}
              >
                Use the customer's shipping address
              </button>
            )}
          </p>
          <div className={page.pair}>
            {ADDRESS_FIELDS.map(({ key, label, wide }) => (
              <div key={key} className={wide ? `${page.field} ${page.fieldWide}` : page.field}>
                <label className={page.label} htmlFor={`asset-${key}`}>
                  {label}
                </label>
                <input
                  id={`asset-${key}`}
                  className={page.input}
                  value={fields[key]}
                  onChange={(event) => set(key, event.target.value)}
                />
              </div>
            ))}
          </div>
        </section>

        <section className={page.card} aria-labelledby="asset-card-notes">
          <h2 id="asset-card-notes" className={page.cardTitle}>
            Notes
          </h2>
          <div className={page.field}>
            <label className={page.label} htmlFor="asset-notes">
              Notes
            </label>
            <textarea
              id="asset-notes"
              className={page.textarea}
              rows={3}
              value={fields.notes}
              onChange={(event) => set("notes", event.target.value)}
            />
          </div>
        </section>
      </form>

      <footer className={page.footer}>
        <button
          type="submit"
          form="asset-form"
          className={page.btnPrimary}
          disabled={saving || !allowed}
        >
          {saving ? "Saving…" : "Save Asset"}
        </button>
        <button type="button" className={page.btnSecondary} onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </footer>

      <CustomerFormDialog
        initialName={newCustomerName}
        onClose={() => setNewCustomerName(null)}
        onSaved={(saved) => {
          setNewCustomerName(null);
          // The pickers ask the server: let them see the new customer too.
          void orgQuery.invalidate(["dms", "assets", "choices", "customer"]);
          pickCustomer(saved);
        }}
      />
    </div>
  );
}
