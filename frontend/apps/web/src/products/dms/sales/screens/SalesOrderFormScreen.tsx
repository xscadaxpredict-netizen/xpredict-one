/**
 * Sales -> Sales Orders -> Edit (a DRAFT only, 2026-11-28), on its own page as
 * every big form is: dates, the customer as the order prints it, addresses, an
 * AMC's period, the lines, terms and notes. A confirmed or void order is a
 * record and opens no form (the server refuses it too).
 *
 *   sales/orders/<orderId>/edit?back=…
 */

import { useEffect, useId, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import type { AmcType, SalesOrder, SalesOrderUpdate } from "../api/types";
import { useSalesOrder, useUpdateSalesOrder } from "../hooks/useSalesOrders";
import { apiErrorMessage } from "../../shared/api/errorMessage";
import { safeBack } from "../quoteFormPath";
import { money } from "../components/salesWords";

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
  };
}

export function SalesOrderFormScreen() {
  const { membership } = useShellContext();
  const { orderId } = useParams<{ orderId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  // Back where the person came from; the Sales Orders list when nothing says.
  const back = search.get("back")
    ? safeBack(search.get("back"), membership.org_slug)
    : `/${membership.org_slug}/dms/sales/orders`;
  const { data: order, isPending, isError } = useSalesOrder(orderId);
  const save = useUpdateSalesOrder();
  const [fields, setFields] = useState<Fields | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    if (order && fields === null) {
      setFields(fieldsOf(order));
      setLines(
        order.items.map((item) => ({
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
        })),
      );
    }
  }, [order, fields]);

  const close = () => void navigate(back);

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
  if (!fields) return null;

  const amc = order.type === "AMC";
  const set = <K extends keyof Fields>(key: K, value: Fields[K]) =>
    setFields((current) => (current ? { ...current, [key]: value } : current));
  const setLine = (key: string, patch: Partial<Line>) =>
    setLines((current) => current.map((line) => (line.key === key ? { ...line, ...patch } : line)));
  const total = lines.reduce(
    (sum, l) => sum + l.quantity * l.base_price * (1 + l.margin / 100) * (1 + l.gst_rate / 100),
    0,
  );

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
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
    save.mutate(
      {
        orderId: order.id,
        body: {
          ...fields,
          expected_date: fields.expected_date || null,
          amc_start: amc ? fields.amc_start || null : null,
          amc_end: amc ? fields.amc_end || null : null,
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
        },
      },
      {
        onSuccess: close,
        onError: (err) => setError(apiErrorMessage(err, "The sales order could not be saved.")),
      },
    );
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
          <button type="button" className={page.back} onClick={close} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>Edit {order.order_no}</h1>
            <p className={page.subtitle}>
              Draft from {[order.quote_no, order.enquiry_no].filter(Boolean).join(" · ")}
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

        <section className={page.card} aria-labelledby="so-customer">
          <h2 id="so-customer" className={page.cardTitle}>
            Customer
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
                <label className={page.label} htmlFor={`so-line-${line.key}`}>
                  Line {index + 1}{line.item_name ? ` · ${line.item_name}` : ""}
                </label>
                <input
                  id={`so-line-${line.key}`}
                  className={page.input}
                  value={line.description}
                  placeholder={line.product_id ? "Description (optional)" : "Description"}
                  onChange={(e) => setLine(line.key, { description: e.target.value })}
                />
              </div>
              <NumberField label="Quantity" value={line.quantity} min={1} onChange={(v) => setLine(line.key, { quantity: Math.max(1, Math.round(v)) })} />
              <NumberField label="Price" value={line.base_price} onChange={(v) => setLine(line.key, { base_price: v })} />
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
            onClick={() =>
              setLines((current) => [
                ...current,
                {
                  key: `new-${String(Date.now())}`,
                  product_id: null,
                  item_name: "",
                  description: "",
                  hsn: "",
                  unit: "nos",
                  base_price: 0,
                  margin: 0,
                  gst_rate: 18,
                  quantity: 1,
                },
              ])
            }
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
        <button type="submit" form="sales-order-form" className={page.btnPrimary} disabled={save.isPending}>
          {save.isPending ? "Saving…" : "Save draft"}
        </button>
        <button type="button" className={page.btnSecondary} onClick={close} disabled={save.isPending}>
          Cancel
        </button>
      </footer>
    </div>
  );
}

function NumberField({
  label,
  value,
  min = 0,
  onChange,
}: {
  label: string;
  value: number;
  min?: number;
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
        onChange={(e) => onChange(Number(e.target.value) || 0)}
      />
    </div>
  );
}
