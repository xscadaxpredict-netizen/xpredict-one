/**
 * Sales -> Sales Orders -> NEW SALES ORDER / EDIT (a DRAFT only), on its own
 * page as every big form is.
 *
 *   sales/orders/new?back=…            a DIRECT order (the owner, 2026-12-02)
 *   sales/orders/<orderId>/edit?back=… a draft, direct or converted
 *
 * A DIRECT ORDER has no quote and no enquiry: like a direct quote, the person
 * picks the CUSTOMER (required, "+ Add new customer" in a dialog), maybe one of
 * their contact persons, and types a REFERENCE (optional); picking the customer
 * fills its details, which stay editable. An enquiry and a quote are tied to an
 * order only by converting the quote (Quotations -> Convert to sales order).
 *
 * Each line's item is searched and picked as on a quote, with "+ Add new item"
 * in a dialog; a catalogue item's price is the catalogue's. A line needs an item
 * or a description. A confirmed or void order is a record and opens no form.
 */

import { useEffect, useId, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import type {
  AmcType,
  Customer,
  ProductPreset,
  QuoteType,
  SalesOrder,
  SalesOrderUpdate,
} from "../api/types";
import {
  useCreateSalesOrder,
  useSalesOrder,
  useUpdateSalesOrder,
} from "../hooks/useSalesOrders";
import { useCustomers, useProductPresets } from "../hooks/useEnquiries";
import { apiErrorMessage } from "../../shared/api/errorMessage";
import { safeBack } from "../quoteFormPath";
import { formatAddress, money } from "../components/salesWords";
import { CustomerPicker } from "../components/CustomerPicker";
import { CustomerFormDialog } from "../components/CustomerFormDialog";
import { SearchPicker } from "../components/SearchPicker";
import { ItemFormDialog } from "../../items/ItemFormDialog";

interface Line {
  key: string;
  product_id: string | null;
  /** The item's name as the line was written (2026-12-02); blank on a custom line. */
  item_name: string;
  description: string;
  hsn: string;
  unit: string;
  base_price: number;
  margin: number;
  gst_rate: number;
  quantity: number;
}

type Fields = Required<Omit<SalesOrderUpdate, "items">>;

function fieldsOf(order: SalesOrder): Fields {
  return {
    order_date: order.order_date,
    expected_date: order.expected_date,
    customer_name: order.customer_name,
    contact_person: order.contact_person,
    phone: order.phone,
    email: order.email,
    gst: order.gst,
    billing_address: order.billing_address,
    shipping_address: order.shipping_address,
    shipping_pincode: order.shipping_pincode,
    amc_type: order.amc_type,
    service_interval: order.service_interval,
    amc_start: order.amc_start,
    amc_end: order.amc_end,
    terms: order.terms,
    notes: order.notes,
    reference_no: order.reference_no ?? "",
  };
}

/** Today, as the date box wants it (the person's own day). */
function today(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${String(d.getFullYear())}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

const NEW_FIELDS: Fields = {
  order_date: today(),
  expected_date: null,
  customer_name: "",
  contact_person: "",
  phone: "",
  email: "",
  gst: "",
  billing_address: "",
  shipping_address: "",
  shipping_pincode: "",
  amc_type: "COMPREHENSIVE",
  service_interval: "",
  amc_start: null,
  amc_end: null,
  terms: "",
  notes: "",
  reference_no: "",
};

const newLine = (): Line => ({
  key: `new-${String(Date.now())}-${String(Math.random())}`,
  product_id: null,
  item_name: "",
  description: "",
  hsn: "",
  unit: "nos",
  base_price: 0,
  margin: 0,
  gst_rate: 18,
  quantity: 1,
});

export function SalesOrderFormScreen() {
  const { membership } = useShellContext();
  const { orderId } = useParams<{ orderId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const ordersPath = `/${membership.org_slug}/dms/sales/orders`;
  // Back where the person came from; the Sales Orders list when nothing says.
  const back = search.get("back") ? safeBack(search.get("back"), membership.org_slug) : ordersPath;
  const { data: order, isPending, isError } = useSalesOrder(orderId);

  if (!orderId) {
    // A new DIRECT order opens beside the list once saved.
    return (
      <OrderForm
        order={undefined}
        onClose={() => void navigate(back)}
        onCreated={(made) => void navigate(`${ordersPath}/${made.id}`)}
      />
    );
  }
  if (isPending) return <div className={page.page}><p className={page.body}>Loading…</p></div>;
  if (isError || !order) {
    return (
      <div className={page.page}>
        <p className={page.body}>That sales order could not be found.</p>
      </div>
    );
  }
  if (order.status !== "DRAFT") {
    return (
      <div className={page.page}>
        <p className={page.body}>
          {order.order_no} is {order.status.toLowerCase()}: only a draft sales order is edited.
        </p>
      </div>
    );
  }
  return <OrderForm key={order.id} order={order} onClose={() => void navigate(back)} />;
}

function OrderForm({
  order,
  onClose,
  onCreated,
}: {
  order: SalesOrder | undefined;
  onClose: () => void;
  onCreated?: (made: SalesOrder) => void;
}) {
  const creating = order === undefined;
  /** A direct order: made with no quote (and so no enquiry). */
  const direct = creating || order.quotation_id === null;
  const access = useAccess();
  const save = useUpdateSalesOrder();
  const create = useCreateSalesOrder();
  const saving = save.isPending || create.isPending;
  const { data: products } = useProductPresets();
  const { data: customers, isFetching: customersRefreshing } = useCustomers();

  const [orderType, setOrderType] = useState<QuoteType>(order?.type ?? "STANDARD");
  const [fields, setFields] = useState<Fields>(order ? fieldsOf(order) : NEW_FIELDS);
  const [lines, setLines] = useState<Line[]>(() =>
    order
      ? order.items.map((item) => ({
          key: item.id,
          product_id: item.product_id,
          item_name: item.item_name ?? "",
          description: item.description,
          hsn: item.hsn,
          unit: item.unit ?? "",
          base_price: Number(item.base_price),
          margin: Number(item.margin),
          gst_rate: Number(item.gst_rate),
          quantity: item.quantity,
        }))
      : [newLine()],
  );
  const [error, setError] = useState("");

  // ---- The customer of a new direct order ----
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [customerTyped, setCustomerTyped] = useState("");
  const [contactId, setContactId] = useState("");
  const [contactTyped, setContactTyped] = useState("");
  const [newCustomerName, setNewCustomerName] = useState<string | null>(null);
  const [madeCustomerId, setMadeCustomerId] = useState<string | null>(null);

  const amc = orderType === "AMC";
  const set = <K extends keyof Fields>(key: K, value: Fields[K]) =>
    setFields((current) => ({ ...current, [key]: value }));

  /** Picking the customer (or their contact person) fills the order's customer details. */
  const fillFromCustomer = (picked: Customer, contact?: Customer["contacts"][number]) => {
    const person = contact ?? picked.contacts[0];
    setFields((current) => ({
      ...current,
      customer_name: picked.name,
      contact_person: person?.name ?? "",
      phone: person?.phone || picked.work_phone || picked.mobile || "",
      email: person?.email || picked.email || "",
      gst: picked.gstin || "",
      billing_address: formatAddress(picked.billing_address),
      shipping_address:
        formatAddress(picked.shipping_address) || formatAddress(picked.billing_address),
      shipping_pincode: (picked.shipping_address.zip_code || picked.billing_address.zip_code || "")
        .slice(0, 10),
    }));
  };

  const pickCustomer = (picked: Customer) => {
    if (picked.id !== customer?.id) {
      setContactId("");
      setContactTyped("");
      fillFromCustomer(picked);
    }
    setCustomer(picked);
    setCustomerTyped(picked.name);
  };

  const typeCustomer = (value: string) => {
    setCustomerTyped(value);
    const match = customers?.find((c) => c.name.trim().toLowerCase() === value.trim().toLowerCase());
    if (match) pickCustomer(match);
    else {
      setCustomer(null);
      setContactId("");
      setContactTyped("");
    }
  };

  // A customer just made in the New Customer dialog: pick it once the list has it.
  useEffect(() => {
    if (!madeCustomerId || !customers) return;
    const made = customers.find((c) => c.id === madeCustomerId);
    if (!made && customersRefreshing) return;
    if (made) pickCustomer(made);
    setMadeCustomerId(null);
    // Once per made customer: `pickCustomer` changes on every render.
  }, [madeCustomerId, customers, customersRefreshing]);

  // ---- Lines: the item searched and picked (2026-12-02), as on a quote ----
  const [itemTyped, setItemTyped] = useState<Record<string, string>>({});
  const [newItemFor, setNewItemFor] = useState<{ lineKey: string; name: string } | null>(null);
  const setLine = (key: string, patch: Partial<Line>) =>
    setLines((current) => current.map((line) => (line.key === key ? { ...line, ...patch } : line)));
  const itemNameOf = (line: Line) =>
    line.item_name || products?.find((p) => p.id === line.product_id)?.name || "";
  const applyItem = (preset: ProductPreset, lineKey: string) => {
    setLine(lineKey, {
      product_id: preset.id,
      item_name: preset.name,
      description: preset.sales_description ?? "",
      hsn: preset.hsn,
      unit: preset.unit ?? "nos",
      base_price: Number(preset.base_price),
      gst_rate: Number(preset.gst_rate),
    });
    setItemTyped((current) => {
      const rest = { ...current };
      delete rest[lineKey];
      return rest;
    });
  };
  const typeItem = (line: Line, text: string) => {
    setItemTyped((current) => ({ ...current, [line.key]: text }));
    const match = products?.find((p) => p.name.trim().toLowerCase() === text.trim().toLowerCase());
    if (match) applyItem(match, line.key);
    else if (line.product_id) setLine(line.key, { product_id: null, item_name: "" });
  };

  const total = lines.reduce(
    (sum, l) => sum + l.quantity * l.base_price * (1 + l.margin / 100) * (1 + l.gst_rate / 100),
    0,
  );

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    if (creating && !customer) {
      setError("Choose the customer this sales order is for.");
      return;
    }
    // A line needs an item or a description (the description is optional, 2026-12-02).
    if (
      lines.length === 0 ||
      lines.some((l) => (!l.product_id && !l.description.trim()) || l.quantity < 1)
    ) {
      setError("Every line needs an item or a description, and a quantity of at least 1.");
      return;
    }
    if (amc && fields.amc_start && fields.amc_end && fields.amc_end < fields.amc_start) {
      setError("The AMC cannot end before it starts.");
      return;
    }
    const body = {
      ...fields,
      expected_date: fields.expected_date || null,
      amc_start: amc ? fields.amc_start || null : null,
      amc_end: amc ? fields.amc_end || null : null,
      // Only a direct order has a reference of its own.
      reference_no: direct ? fields.reference_no : undefined,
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
    const onError = (err: unknown) =>
      setError(apiErrorMessage(err, "The sales order could not be saved."));
    if (creating) {
      create.mutate(
        { ...body, customer_id: customer!.id, contact_id: contactId || null, type: orderType },
        { onSuccess: (made) => onCreated?.(made), onError },
      );
    } else {
      save.mutate({ orderId: order.id, body }, { onSuccess: onClose, onError });
    }
  };

  const text = (key: keyof Fields, label: string, wide = false) => (
    <div className={wide ? page.fieldWide : page.field}>
      <label className={page.label} htmlFor={`so-${key}`}>
        {label}
      </label>
      <input
        id={`so-${key}`}
        className={page.input}
        value={fields[key] ?? ""}
        onChange={(e) => set(key, e.target.value as never)}
      />
    </div>
  );
  const date = (key: "order_date" | "expected_date" | "amc_start" | "amc_end", label: string) => (
    <div className={page.field}>
      <label className={page.label} htmlFor={`so-${key}`}>
        {label}
      </label>
      <input
        id={`so-${key}`}
        type="date"
        className={page.input}
        value={fields[key] ?? ""}
        onChange={(e) => set(key, e.target.value || null)}
      />
    </div>
  );
  const area = (key: "billing_address" | "shipping_address" | "terms" | "notes", label: string) => (
    <div className={page.fieldWide}>
      <label className={page.label} htmlFor={`so-${key}`}>
        {label}
      </label>
      <textarea
        id={`so-${key}`}
        className={page.textarea}
        rows={3}
        value={fields[key]}
        onChange={(e) => set(key, e.target.value)}
      />
    </div>
  );

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button type="button" className={page.back} onClick={onClose} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>{creating ? "New Sales Order" : `Edit ${order.order_no}`}</h1>
            <p className={page.subtitle}>
              {creating
                ? "A direct order for a customer. An order from a quote is made by converting the quote."
                : direct
                  ? "A direct order: no quote or enquiry."
                  : `Draft from ${[order.quote_no, order.enquiry_no].filter(Boolean).join(" · ")}`}
            </p>
          </div>
        </div>
      </header>

      <form id="sales-order-form" className={page.body} onSubmit={submit} noValidate>
        {error && (
          <div className={page.banner} role="alert">
            {error}
          </div>
        )}

        <section className={page.card} aria-labelledby="so-order">
          <h2 id="so-order" className={page.cardTitle}>
            Order
          </h2>
          <div className={page.pair}>
            {creating && (
              <div className={page.field}>
                <label className={page.label} htmlFor="so-type">
                  Order type
                </label>
                <select
                  id="so-type"
                  className={page.select}
                  value={orderType}
                  onChange={(e) => setOrderType(e.target.value as QuoteType)}
                >
                  <option value="STANDARD">Standard</option>
                  <option value="AMC">AMC</option>
                </select>
              </div>
            )}
            {/* A DIRECT order's reference, typed freely (2026-12-02); an order from a
                quote is referred to by its quote and enquiry. */}
            {direct && text("reference_no", "Reference")}
            {creating && (
              <>
                <div className={page.fieldWide}>
                  <label className={page.label} htmlFor="so-customer">
                    Customer<span className={page.required}>*</span>
                  </label>
                  <CustomerPicker
                    inputId="so-customer"
                    customers={customers}
                    value={customerTyped}
                    selectedId={customer?.id ?? null}
                    onType={typeCustomer}
                    onPick={pickCustomer}
                    onAddNew={
                      access.can("dms.customer.create")
                        ? (name) => setNewCustomerName(name)
                        : undefined
                    }
                  />
                </div>
                <div className={page.field}>
                  <label className={page.label} htmlFor="so-contact">
                    Contact person
                  </label>
                  <SearchPicker
                    items={customer?.contacts ?? []}
                    value={contactTyped}
                    selectedId={contactId || null}
                    onType={(value) => {
                      setContactTyped(value);
                      const named = (customer?.contacts ?? []).filter(
                        (c) => c.name.trim().toLowerCase() === value.trim().toLowerCase(),
                      );
                      setContactId(named.length === 1 ? named[0]!.id : "");
                    }}
                    onPick={(person) => {
                      setContactId(person.id);
                      setContactTyped(person.name);
                      if (customer) fillFromCustomer(customer, person);
                    }}
                    meta={(c) => [c.phone, c.email].filter(Boolean).join(" · ")}
                    noun={{ one: "contact person", many: "contact persons" }}
                    inputId="so-contact"
                    emptyHint={customer ? undefined : "Pick the customer first."}
                    disabled={!customer}
                  />
                </div>
              </>
            )}
            {date("order_date", "Order date")}
            {date("expected_date", amc ? "Start of service" : "Expected delivery")}
          </div>
        </section>

        {amc && (
          <section className={page.card} aria-labelledby="so-amc">
            <h2 id="so-amc" className={page.cardTitle}>
              AMC contract
            </h2>
            <div className={page.pair}>
              {date("amc_start", "Contract starts")}
              {date("amc_end", "Contract ends")}
              <div className={page.field}>
                <label className={page.label} htmlFor="so-amc_type">
                  AMC type
                </label>
                <select
                  id="so-amc_type"
                  className={page.select}
                  value={fields.amc_type}
                  onChange={(e) => set("amc_type", e.target.value as AmcType)}
                >
                  <option value="COMPREHENSIVE">Comprehensive</option>
                  <option value="NON_COMPREHENSIVE">Non-Comprehensive</option>
                </select>
              </div>
              {text("service_interval", "Service interval")}
            </div>
            <p className={page.hint}>
              Needed to confirm. A renewal starts after the site&apos;s current AMC ends.
            </p>
          </section>
        )}

        <section className={page.card} aria-labelledby="so-customer-details">
          <h2 id="so-customer-details" className={page.cardTitle}>
            Customer details
          </h2>
          <div className={page.pair}>
            {text("customer_name", "Name")}
            {text("contact_person", "Contact person")}
            {text("phone", "Phone")}
            {text("email", "Email")}
            {text("gst", "GSTIN")}
            {text("shipping_pincode", "Shipping pincode")}
            {area("billing_address", "Billing address")}
            {area("shipping_address", "Shipping address")}
          </div>
        </section>

        <section className={page.card} aria-labelledby="so-lines">
          <h2 id="so-lines" className={page.cardTitle}>
            Lines · {money(total.toFixed(2))}
          </h2>
          {lines.map((line, index) => (
            <div key={line.key} className={page.pair}>
              <div className={page.fieldWide}>
                <span className={page.label}>Line {index + 1}</span>
                <SearchPicker
                  items={products}
                  value={itemTyped[line.key] ?? itemNameOf(line)}
                  selectedId={line.product_id}
                  onType={(value) => typeItem(line, value)}
                  onPick={(picked) => applyItem(picked, line.key)}
                  onAddNew={
                    access.can("dms.item.create")
                      ? (name) => setNewItemFor({ lineKey: line.key, name })
                      : undefined
                  }
                  meta={(p) =>
                    [p.item_code, `₹${Number(p.base_price).toLocaleString("en-IN")}`]
                      .filter(Boolean)
                      .join(" · ")
                  }
                  searchText={(p) => [p.item_code, p.hsn].filter(Boolean).join(" ")}
                  noun={{ one: "item", many: "items" }}
                  inputId={`so-item-${line.key}`}
                  ariaLabel={`Item on line ${String(index + 1)}`}
                  emptyHint="Pick an item, or leave it and type a description."
                />
                <input
                  className={page.input}
                  aria-label={`Description on line ${String(index + 1)}`}
                  value={line.description}
                  placeholder={line.product_id ? "Description (optional)" : "Description"}
                  onChange={(e) => setLine(line.key, { description: e.target.value })}
                  style={{ marginTop: "var(--space-2)" }}
                />
              </div>
              <NumberField
                label="Quantity"
                value={line.quantity}
                min={1}
                onChange={(v) => setLine(line.key, { quantity: Math.max(1, Math.round(v)) })}
              />
              <NumberField
                label="Price"
                value={line.base_price}
                // A catalogue item's price is the catalogue's (the server's rule too).
                readOnly={Boolean(line.product_id)}
                onChange={(v) => setLine(line.key, { base_price: v })}
              />
              <NumberField label="Margin %" value={line.margin} onChange={(v) => setLine(line.key, { margin: v })} />
              <NumberField label="GST %" value={line.gst_rate} onChange={(v) => setLine(line.key, { gst_rate: v })} />
              <div className={page.field}>
                <button
                  type="button"
                  className={page.btnSecondary}
                  onClick={() => setLines((current) => current.filter((l) => l.key !== line.key))}
                  disabled={lines.length === 1}
                >
                  Remove line
                </button>
              </div>
            </div>
          ))}
          <button
            type="button"
            className={page.btnSecondary}
            onClick={() => setLines((current) => [...current, newLine()])}
          >
            Add line
          </button>
        </section>

        <section className={page.card} aria-labelledby="so-terms">
          <h2 id="so-terms" className={page.cardTitle}>
            Terms and notes
          </h2>
          {area("terms", "Terms & conditions")}
          {area("notes", "Notes")}
        </section>
      </form>

      <footer className={page.footer}>
        <button type="submit" form="sales-order-form" className={page.btnPrimary} disabled={saving}>
          {saving ? "Saving…" : "Save draft"}
        </button>
        <button type="button" className={page.btnSecondary} onClick={onClose} disabled={saving}>
          Cancel
        </button>
      </footer>

      <CustomerFormDialog
        initialName={newCustomerName}
        onClose={() => setNewCustomerName(null)}
        onSaved={(saved) => {
          setNewCustomerName(null);
          setMadeCustomerId(saved.id);
        }}
      />
      <ItemFormDialog
        initialName={newItemFor?.name ?? null}
        onClose={() => setNewItemFor(null)}
        onSaved={(saved) => {
          if (newItemFor) applyItem(saved, newItemFor.lineKey);
          setNewItemFor(null);
        }}
      />
    </div>
  );
}

function NumberField({
  label,
  value,
  min = 0,
  readOnly = false,
  onChange,
}: {
  label: string;
  value: number;
  min?: number;
  readOnly?: boolean;
  onChange: (value: number) => void;
}) {
  const id = useId();
  return (
    <div className={page.field}>
      <label className={page.label} htmlFor={id}>
        {label}
      </label>
      <input
        id={id}
        type="number"
        min={min}
        step="any"
        className={page.input}
        value={value}
        readOnly={readOnly}
        onChange={(e) => onChange(Number(e.target.value) || 0)}
      />
    </div>
  );
}
