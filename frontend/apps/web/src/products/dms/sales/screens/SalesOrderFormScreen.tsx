/**
 * Sales -> Sales Orders -> NEW SALES ORDER / EDIT (draft or confirmed, until invoiced -- 2026-12-15), on its own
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
 * THE LINES ARE THE QUOTE'S TABLE (`LineItemsCard`, the owner, 2026-12-02):
 * item searched and picked ("+ Add new item" in a dialog), Qty, Unit, Base,
 * Margin, Tax, Total, and the totals under it. A line needs an item or a
 * description. A confirmed or void order is a record and opens no form.
 */

import { dmsAccess } from "../../../../shared/appContext";
import { useEffect, useState, type ReactNode } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import type {
  Customer,
  QuotationItem,
  QuoteType,
  SalesOrder,
  SalesOrderUpdate,
} from "../api/types";
import {
  useCreateSalesOrder,
  useSalesOrder,
  useUpdateSalesOrder,
} from "../hooks/useSalesOrders";
import { useCustomers, useDealerProfile, useProductPresets } from "../hooks/useEnquiries";
import { PartyCards } from "../components/PartyCards";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import { safeBack } from "../quoteFormPath";
import { formatAddress } from "../components/salesWords";
import { AmcTypeSelect } from "../components/AmcTypeSelect";
import { CustomerPicker } from "../components/CustomerPicker";
import { CustomerFormDialog } from "../components/CustomerFormDialog";
import { SearchPicker } from "../../../../shared/components/SearchPicker";
import { LineItemsCard, emptyLine } from "../components/LineItemsCard";
import { OwnerField, useOwnerPick } from "../../../../shared/components/OwnerField";

type Fields = Required<Omit<SalesOrderUpdate, "items" | "owner_user_id">>;

function fieldsOf(order: SalesOrder): Fields {
  return {
    from_company_name: order.from_company_name || order.from_details.company_name,
    from_address: order.from_address || order.from_details.address,
    from_phone: order.from_phone || order.from_details.phone || "",
    from_email: order.from_email || order.from_details.email || "",
    from_state: order.from_state || order.from_details.state || "",
    from_gst: order.from_gst || order.from_details.gst || "",
    from_pan: order.from_pan || order.from_details.pan || "",
    pan: order.pan,
    place_of_supply: order.place_of_supply,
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
    amc_type_id: order.amc_type_id,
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
  from_company_name: "",
  from_address: "",
  from_phone: "",
  from_email: "",
  from_state: "",
  from_gst: "",
  from_pan: "",
  pan: "",
  place_of_supply: "",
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
  amc_type_id: null,
  service_interval: "",
  amc_start: null,
  amc_end: null,
  terms: "",
  notes: "",
  reference_no: "",
};

/** Accounts (2026-12-23): what the lines are short of, drawn under them. */
type StockNote = (lines: ReturnType<typeof emptyLine>[], orderId?: string) => ReactNode;

export function SalesOrderFormScreen({
  ordersPath: customOrdersPath,
  stockNote,
}: {
  ordersPath?: string;
  stockNote?: StockNote;
} = {}) {
  const { membership } = useShellContext();
  const { orderId } = useParams<{ orderId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const ordersPath = customOrdersPath ?? `/${membership.org_slug}/dms/sales/orders`;
  const rawBack = search.get("back");
  const back = customOrdersPath
    ? rawBack && rawBack.startsWith(`/${membership.org_slug}/`) && !rawBack.startsWith("//")
      ? rawBack
      : ordersPath
    : rawBack
      ? safeBack(rawBack, membership.org_slug)
      : ordersPath;
  const { data: order, isPending, isError } = useSalesOrder(orderId);

  if (!orderId) {
    // A new DIRECT order opens beside the list once saved.
    return (
      <OrderForm
        stockNote={stockNote}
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
  // Until it is invoiced (the owner, 2026-12-15: no draft step, so a confirmed
  // order must still be correctable).
  if (order.status !== "DRAFT" && order.status !== "CONFIRMED") {
    return (
      <div className={page.page}>
        <p className={page.body}>
          {order.order_no} is {order.status.toLowerCase().replace("_", " ")}: it can no longer be
          edited.
        </p>
      </div>
    );
  }
  return (
    <OrderForm
      key={order.id}
      stockNote={stockNote}
      order={order}
      onClose={() => void navigate(back)}
    />
  );
}

function OrderForm({
  order,
  onClose,
  onCreated,
  stockNote,
}: {
  stockNote?: StockNote;
  order: SalesOrder | undefined;
  onClose: () => void;
  onCreated?: (made: SalesOrder) => void;
}) {
  const owner = useOwnerPick("sales", order?.owner, order?.territory_id);
  const creating = order === undefined;
  /** A direct order: made with no quote (and so no enquiry). */
  const direct = creating || order.quotation_id === null;
  const { membership } = useShellContext();
  const access = dmsAccess(membership);
  const save = useUpdateSalesOrder();
  const create = useCreateSalesOrder();
  const saving = save.isPending || create.isPending;
  // R3: only items that fit the order's territory.
  const { data: products } = useProductPresets(order?.territory_id);
  const { data: customers, isFetching: customersRefreshing } = useCustomers();

  const [orderType, setOrderType] = useState<QuoteType>(order?.type ?? "STANDARD");
  const [fields, setFields] = useState<Fields>(order ? fieldsOf(order) : NEW_FIELDS);
  const [lines, setLines] = useState<QuotationItem[]>(() =>
    order
      ? order.items.map((item) => ({
          id: item.id,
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
      : [emptyLine()],
  );
  const [error, setError] = useState("");

  // ---- The customer of a new direct order ----
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [customerTyped, setCustomerTyped] = useState("");
  const [contactId, setContactId] = useState("");
  const [contactTyped, setContactTyped] = useState("");
  const [newCustomerName, setNewCustomerName] = useState<string | null>(null);
  const [madeCustomerId, setMadeCustomerId] = useState<string | null>(null);

  // A NEW order's "From" starts from the dealer profile, as a new quote's does.
  const { data: dealerProfile } = useDealerProfile();
  useEffect(() => {
    if (!creating || !dealerProfile) return;
    setFields((current) =>
      current.from_company_name
        ? current
        : {
            ...current,
            from_company_name:
              dealerProfile.company_name || membership.unit_name || membership.org_name || "",
            from_address: dealerProfile.address,
            from_phone: dealerProfile.phone,
            from_email: dealerProfile.email,
            from_state: dealerProfile.state,
            from_gst: dealerProfile.gstin,
            from_pan: dealerProfile.pan,
          },
    );
  }, [creating, dealerProfile]);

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
      pan: picked.pan || "",
      place_of_supply: picked.place_of_supply || picked.billing_address.state || "",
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

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    if (creating && !customer) {
      setError("Choose the customer this sales order is for.");
      return;
    }
    // As on a quote: who sells and the customer's billing address are needed.
    if (!fields.from_company_name.trim() || !fields.from_address.trim() || !fields.billing_address.trim()) {
      setError("Fill in our company name and address, and the customer's billing address.");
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
    if (amc && !fields.amc_type_id && !order?.amc_type) {
      setError("Choose the AMC type.");
      return;
    }
    if (amc && fields.amc_start && fields.amc_end && fields.amc_end < fields.amc_start) {
      setError("The AMC cannot end before it starts.");
      return;
    }
    const body = {
      ...owner.body,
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
                  : `From ${[order.quote_no, order.enquiry_no].filter(Boolean).join(" · ")}`}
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
            {amc && date("expected_date", "Start of service")}
          </div>
          <OwnerField
            module="sales"
            id="order-owner"
            value={owner.value}
            onChange={owner.setValue}
            current={order?.owner}
            territoryId={order?.territory_id}
          />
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
                  AMC type<span className={page.required}>*</span>
                </label>
                <AmcTypeSelect
                  id="so-amc_type"
                  className={page.select}
                  territory={order?.territory_id ?? customer?.territory_id}
                  value={fields.amc_type_id ?? ""}
                  onChange={(typeId) => set("amc_type_id", typeId || null)}
                  kept={
                    order?.amc_type ? { id: order.amc_type_id, name: order.amc_type } : undefined
                  }
                />
              </div>
              {text("service_interval", "Service interval")}
            </div>
            <p className={page.hint}>
              Needed to confirm. A renewal starts after the site&apos;s current AMC ends.
            </p>
          </section>
        )}

        {/* FROM / TO, laid out as a quote's (the owner, 2026-12-02). */}
        <PartyCards
          from={{
            company_name: fields.from_company_name,
            phone: fields.from_phone,
            email: fields.from_email,
            state: fields.from_state,
            address: fields.from_address,
            gst: fields.from_gst,
            pan: fields.from_pan,
          }}
          to={{
            company_name: fields.customer_name,
            contact_person: fields.contact_person,
            phone: fields.phone,
            email: fields.email,
            state: fields.place_of_supply,
            address: fields.billing_address,
            gst: fields.gst,
            pan: fields.pan,
          }}
          onFrom={(patch) =>
            setFields((current) => {
              const next = { ...current };
              for (const [key, value] of Object.entries(patch)) {
                (next as Record<string, unknown>)[`from_${key}`] = value;
              }
              return next;
            })
          }
          onTo={(patch) =>
            setFields((current) => ({
              ...current,
              ...(patch.contact_person !== undefined && { contact_person: patch.contact_person }),
              ...(patch.phone !== undefined && { phone: patch.phone }),
              ...(patch.email !== undefined && { email: patch.email }),
              ...(patch.state !== undefined && { place_of_supply: patch.state }),
              ...(patch.address !== undefined && { billing_address: patch.address }),
              ...(patch.gst !== undefined && { gst: patch.gst }),
              ...(patch.pan !== undefined && { pan: patch.pan }),
            }))
          }
          toNameTitle={
            creating
              ? "The customer's name. Pick another customer above to change it."
              : "The customer the order is for."
          }
          toExtra={
            <>
              {area("shipping_address", "Shipping Address")}
              {text("shipping_pincode", "Shipping Pincode")}
            </>
          }
        />

        {/* The quote's line table (2026-12-02). */}
        <LineItemsCard lines={lines} onChange={setLines} products={products} idPrefix="so-item" />
        {stockNote?.(lines, order?.id)}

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
          {saving
            ? "Saving…"
            : !creating
              ? "Save"
              : // Confirmed as it is made by whoever may confirm (2026-12-15); an AMC
                // still waits for its Confirm, which chooses its site.
                access.can("dms.order.confirm") && !amc
                ? "Create sales order"
                : "Save draft"}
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
    </div>
  );
}
