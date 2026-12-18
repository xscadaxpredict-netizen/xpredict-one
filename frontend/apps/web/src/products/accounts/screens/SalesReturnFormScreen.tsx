import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon, PlusIcon, Trash2Icon } from "lucide-react";
import { formPageStyles as page, listPageStyles as listStyles } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { NewItemDialog } from "../../dms/items/NewItemDialog";
import { useItems } from "../../dms/items/hooks/useItems";
import { CustomerFormDialog } from "../../dms/sales/components/CustomerFormDialog";
import { CustomerPicker } from "../../dms/sales/components/CustomerPicker";
import { SearchPicker } from "../../../shared/components/SearchPicker";
import { ItemSearch } from "../../dms/sales/components/SearchSelect";
import { useCustomerDirectory } from "../../dms/sales/hooks/useCustomerDirectory";
import { rupees } from "../../dms/sales/components/salesWords";
import { apiErrorMessage } from "../../../shared/api/errorMessage";
import type { SalesReturn, SalesReturnItemPayload } from "../api/types";
import {
  useAccountsInvoices,
  useAccountsSalesOrders,
  useCreateSalesReturn,
  useSalesReturns,
  useUpdateSalesReturn,
} from "../hooks/useAccounts";

interface LineDraft {
  product_id: string;
  invoice_item_id: string;
  /** Against an invoice: how many it invoiced, and how many may still come back. */
  invoiced?: number;
  left?: number;
  description: string;
  hsn_code: string;
  unit: string;
  quantity: number;
  rate: string;
  gst_rate: string;
}

const emptyLine = (): LineDraft => ({
  product_id: "",
  invoice_item_id: "",
  description: "",
  hsn_code: "",
  unit: "nos",
  quantity: 1,
  rate: "0",
  gst_rate: "18",
});

/** Paise, as the backend keeps them. */
const paise = (n: number) => Math.round(n * 100) / 100;

/** A line's credit: taxable, GST, total -- what the return takes off. */
function lineCredit(line: LineDraft) {
  const taxable = paise((Number(line.quantity) || 0) * (Number(line.rate) || 0));
  const gst = paise((taxable * (Number(line.gst_rate) || 0)) / 100);
  return { taxable, gst, total: paise(taxable + gst) };
}

/**
 * Invoice line id -> quantity on this invoice's OTHER returns that still count
 * (draft or received, not cancelled) -- the backend refuses more than is left.
 */
function returnedElsewhere(
  returns: SalesReturn[] | undefined,
  invoiceId: string,
  exceptId: string | undefined,
): Map<string, number> {
  const taken = new Map<string, number>();
  for (const sr of returns ?? []) {
    if (sr.invoice_id !== invoiceId || sr.id === exceptId || sr.status === "CANCELLED") continue;
    for (const item of sr.items) {
      if (!item.invoice_item_id) continue;
      taken.set(item.invoice_item_id, (taken.get(item.invoice_item_id) ?? 0) + item.quantity);
    }
  }
  return taken;
}

export function SalesReturnFormScreen() {
  const { membership } = useShellContext();
  const { returnId } = useParams<{ returnId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();

  const basePath = `/${membership.org_slug}/accounts/sales/returns`;
  const rawBack = search.get("back");
  const back =
    rawBack && rawBack.startsWith(`/${membership.org_slug}/accounts/`) ? rawBack : basePath;
  const initialInvoiceId = search.get("invoice") ?? "";
  const initialOrderId = search.get("sales_order") ?? "";

  const { data: returns, isPending } = useSalesReturns();
  const { data: invoices } = useAccountsInvoices();
  const { data: orders } = useAccountsSalesOrders();
  const { data: customers } = useCustomerDirectory();
  const { data: catalogItems } = useItems();

  const existing = returnId ? returns?.find((sr) => sr.id === returnId) : undefined;
  const createReturn = useCreateSalesReturn();
  const updateReturn = useUpdateSalesReturn();
  const saving = createReturn.isPending || updateReturn.isPending;

  const [invoiceId, setInvoiceId] = useState(initialInvoiceId);
  const [invoiceTyped, setInvoiceTyped] = useState("");
  const [salesOrderId, setSalesOrderId] = useState(initialOrderId);
  const [orderTyped, setOrderTyped] = useState("");
  const [customerId, setCustomerId] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [returnDate, setReturnDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [reason, setReason] = useState("");
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState<LineDraft[]>([emptyLine()]);
  const [error, setError] = useState("");
  const [prefilled, setPrefilled] = useState(false);

  const [addingCustomer, setAddingCustomer] = useState<string | null>(null);
  const [addingItem, setAddingItem] = useState<{ idx: number; name: string } | null>(null);

  const invoiceOptions = useMemo(
    () =>
      (invoices ?? [])
        .filter((inv) => inv.status !== "VOID")
        // An order picked first narrows the invoices to ITS invoices (2026-12-16).
        .filter((inv) => !salesOrderId || inv.sales_order_id === salesOrderId)
        .map((inv) => ({
          id: inv.id,
          name: inv.invoice_no,
          buyer: inv.buyer_name,
          date: inv.invoice_date,
        })),
    [invoices, salesOrderId],
  );
  const orderOptions = useMemo(
    () =>
      (orders ?? []).map((ord) => ({
        id: ord.id,
        name: ord.order_no,
        customer: ord.customer_name,
        companyId: ord.company_id ?? "",
        date: ord.order_date,
      })),
    [orders],
  );

  useEffect(() => {
    if (!existing) return;
    setInvoiceId(existing.invoice_id ?? "");
    setInvoiceTyped(existing.invoice_no ?? "");
    setSalesOrderId(existing.sales_order_id ?? "");
    setOrderTyped(existing.order_no ?? "");
    setCustomerId(existing.customer_id ?? "");
    setCustomerName(existing.customer_name);
    setReturnDate(existing.return_date);
    setReason(existing.reason);
    setNotes(existing.notes);
    setLines(
      existing.items.length > 0
        ? existing.items.map((item) => ({
            product_id: item.product_id ?? "",
            invoice_item_id: item.invoice_item_id ?? "",
            description: item.description,
            hsn_code: item.hsn_code,
            unit: item.unit,
            quantity: item.quantity,
            rate: item.rate,
            gst_rate: item.gst_rate,
          }))
        : [emptyLine()],
    );
  }, [existing]);

  // Editing a return against an invoice: the invoice's lines, with this return's quantities.
  useEffect(() => {
    if (!existing?.invoice_id || !invoices) return;
    const chosen = new Map(
      existing.items
        .filter((item) => item.invoice_item_id)
        .map((item) => [item.invoice_item_id as string, item.quantity]),
    );
    const built = invoiceLines(existing.invoice_id, chosen);
    if (built.length > 0) setLines(built);
    // Once per return and invoice list: `invoiceLines` changes every render.
  }, [existing, invoices]);

  /**
   * ORDER AND INVOICE ARE ONE CHOICE (the owner, 2026-12-16: "if both are
   * selected which will it show?"). The INVOICE decides: picking one fills in
   * its order, locked. Picking an order first narrows the invoices to its own,
   * and takes the invoice straight away when it has just one; an order not yet
   * invoiced keeps typed lines.
   */
  const handleOrderPick = (pickedId: string) => {
    const ord = orders?.find((o) => o.id === pickedId);
    if (!ord) return;
    setSalesOrderId(ord.id);
    setOrderTyped(ord.order_no);
    setCustomerId(ord.company_id ?? "");
    setCustomerName(ord.customer_name);
    const its = (invoices ?? []).filter(
      (inv) => inv.sales_order_id === ord.id && inv.status !== "VOID",
    );
    const [only] = its;
    if (its.length === 1 && only) handleInvoicePick(only.id);
  };

  /** Clearing the invoice clears what came with it: its order and its lines. */
  const clearInvoice = () => {
    setInvoiceId("");
    setSalesOrderId("");
    setOrderTyped("");
    setLines([emptyLine()]);
  };

  const handleInvoicePick = (pickedId: string) => {
    setInvoiceId(pickedId);
    const inv = invoices?.find((i) => i.id === pickedId);
    if (!inv) return;
    setInvoiceTyped(inv.invoice_no);
    setSalesOrderId(inv.sales_order_id ?? "");
    setOrderTyped(inv.order_no ?? "");
    setCustomerId(inv.company_id ?? "");
    setCustomerName(inv.buyer_name);
    if (inv.items.length > 0) {
      setLines(invoiceLines(inv.id, new Map()));
    }
  };

  /**
   * THE INVOICE'S OWN LINES (2026-12-16): a return against an invoice takes
   * only them -- no lines added -- each with what was invoiced and what is
   * left to return. `chosen` holds quantities already on this return (edit);
   * a new return starts with everything left, to be brought down.
   */
  const invoiceLines = (id: string, chosen: Map<string, number> | null): LineDraft[] => {
    const inv = invoices?.find((i) => i.id === id);
    if (!inv) return [];
    const taken = returnedElsewhere(returns, id, existing?.id);
    return inv.items.map((item) => {
      const left = Math.max(item.quantity - (taken.get(item.id) ?? 0), 0);
      return {
        product_id: item.product_id ?? "",
        invoice_item_id: item.id,
        invoiced: item.quantity,
        left,
        description: item.description,
        hsn_code: item.hsn ?? "",
        unit: item.unit,
        quantity: chosen && chosen.size > 0 ? (chosen.get(item.id) ?? 0) : left,
        rate: item.rate,
        gst_rate: item.gst_rate,
      };
    });
  };

  useEffect(() => {
    if (existing || prefilled) return;
    if (initialInvoiceId && invoices) {
      handleInvoicePick(initialInvoiceId);
      setPrefilled(true);
    } else if (initialOrderId && orders) {
      const ord = orders.find((o) => o.id === initialOrderId);
      if (ord) {
        setOrderTyped(ord.order_no);
        setCustomerId(ord.company_id ?? "");
        setCustomerName(ord.customer_name);
      }
      setPrefilled(true);
    }
  }, [existing, prefilled, initialInvoiceId, initialOrderId, invoices, orders]);

  const handleCustomerType = (value: string) => {
    setCustomerName(value);
    const match = customers?.find((c) => c.name.trim().toLowerCase() === value.trim().toLowerCase());
    setCustomerId(match?.id ?? "");
  };

  const handleCatalogPick = (idx: number, productId: string) => {
    const item = catalogItems?.find((p) => p.id === productId);
    setLines((prev) =>
      prev.map((line, i) =>
        i !== idx
          ? line
          : item
            ? {
                ...line,
                product_id: item.id,
                description: item.name,
                hsn_code: item.hsn ?? "",
                unit: item.unit ?? "nos",
                rate: String(item.base_price ?? 0),
                gst_rate: String(item.gst_rate ?? 18),
              }
            : { ...line, product_id: "" },
      ),
    );
  };

  const pickedInvoice = invoiceId ? invoices?.find((i) => i.id === invoiceId) : undefined;
  const orderInvoiceCount = salesOrderId
    ? (invoices ?? []).filter((i) => i.sales_order_id === salesOrderId && i.status !== "VOID").length
    : 0;
  const orderHint = !salesOrderId
    ? ""
    : orderInvoiceCount === 0
      ? "Not invoiced yet — enter the items that came back below."
      : `Pick which of its ${String(orderInvoiceCount)} invoices the goods came from.`;
  const fromInvoice = Boolean(invoiceId) && lines.some((l) => l.invoice_item_id);
  const credit = lines.reduce(
    (sum, line) => {
      const c = lineCredit(line);
      return { taxable: sum.taxable + c.taxable, gst: sum.gst + c.gst, total: sum.total + c.total };
    },
    { taxable: 0, gst: 0, total: 0 },
  );
  const interState = pickedInvoice?.tax_mode === "INTER";
  // The credit note's total is rounded to the rupee, as an invoice's is.
  const creditTotal = Math.round(credit.taxable + credit.gst);
  const roundOff = paise(creditTotal - (credit.taxable + credit.gst));

  if (returnId && isPending) return <p className={listStyles.missing}>Loading sales return…</p>;
  if (returnId && !existing) {
    return (
      <p className={listStyles.missing} role="status">
        That sales return does not exist.{" "}
        <Link to={back} className={listStyles.linkButton}>
          Go back
        </Link>
      </p>
    );
  }

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    setError("");
    const over = fromInvoice ? lines.find((l) => l.quantity > (l.left ?? 0)) : undefined;
    if (over) {
      setError(
        `${over.description || "A line"}: only ${String(over.left ?? 0)} of ${String(over.invoiced ?? 0)} are left to return.`,
      );
      return;
    }
    const items: SalesReturnItemPayload[] = lines
      .filter((l) => (fromInvoice ? l.quantity > 0 : l.description.trim()))
      .map((l) => ({
        product_id: l.product_id || null,
        invoice_item_id: l.invoice_item_id || null,
        description: l.description.trim(),
        hsn_code: l.hsn_code.trim(),
        unit: l.unit.trim(),
        quantity: fromInvoice ? Number(l.quantity) : Number(l.quantity) || 1,
        rate: l.rate || "0",
        gst_rate: l.gst_rate || "18",
      }));

    if (!customerName.trim()) {
      setError("Select a customer or enter a customer name.");
      return;
    }
    if (items.length === 0) {
      setError(
        fromInvoice
          ? "Enter how many of at least one item came back."
          : "Add at least one returned item.",
      );
      return;
    }

    const payload = {
      return_date: returnDate,
      customer_id: customerId || null,
      sales_order_id: salesOrderId || null,
      invoice_id: invoiceId || null,
      customer_name: customerName.trim(),
      reason: reason.trim(),
      notes: notes.trim(),
      items,
    };

    if (existing) {
      updateReturn.mutate(
        { returnId: existing.id, payload },
        {
          onSuccess: (saved) => void navigate(`${basePath}/${saved.id}`),
          onError: (err) => setError(apiErrorMessage(err, "Could not update sales return.")),
        },
      );
    } else {
      createReturn.mutate(payload, {
        onSuccess: (saved) => void navigate(`${basePath}/${saved.id}`),
        onError: (err) => setError(apiErrorMessage(err, "Could not create sales return.")),
      });
    }
  };

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <Link to={back} className={page.back} aria-label="Back to sales returns">
            <ArrowLeftIcon size={18} />
          </Link>
          <div>
            <h1 className={page.title}>
              {existing ? `Edit ${existing.return_no}` : "New Sales Return"}
            </h1>
            <p className={page.subtitle}>
              Link an invoice or sales order, or search and pick a customer for a standalone return.
            </p>
          </div>
        </div>
      </header>

      <form id="sales-return-form" onSubmit={onSubmit} className={page.body} noValidate>
        {error && (
          <p className={page.banner} role="alert">
            {error}
          </p>
        )}

        <section className={page.card}>
          <h2 className={page.cardTitle}>Return Details</h2>
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="sr-invoice">
                Invoice (optional)
              </label>
              <SearchPicker
                inputId="sr-invoice"
                items={invoiceOptions}
                value={invoiceTyped}
                selectedId={invoiceId || null}
                noun={{ one: "invoice", many: "invoices" }}
                emptyHint="Optional — leave blank for standalone return"
                onType={(text) => {
                  setInvoiceTyped(text);
                  if (!text.trim() && invoiceId) clearInvoice();
                }}
                onPick={(opt) => handleInvoicePick(opt.id)}
                meta={(opt) => `${opt.buyer} · ${opt.date}`}
                searchText={(opt) => `${opt.name} ${opt.buyer}`}
              />
            </div>

            <div className={page.field}>
              <label className={page.label} htmlFor="sr-order">
                Sales Order (optional)
              </label>
              {invoiceId ? (
                <>
                  <input
                    id="sr-order"
                    className={page.input}
                    value={orderTyped || "None — a standalone invoice"}
                    readOnly
                  />
                  <span className={page.hint}>
                    From {pickedInvoice?.invoice_no ?? "the invoice"}. Clear the invoice to change it.
                  </span>
                </>
              ) : (
                <>
                <SearchPicker
                  inputId="sr-order"
                  items={orderOptions}
                  value={orderTyped}
                  selectedId={salesOrderId || null}
                  noun={{ one: "sales order", many: "sales orders" }}
                  emptyHint="Optional"
                  onType={(text) => {
                    setOrderTyped(text);
                    if (!text.trim()) setSalesOrderId("");
                  }}
                  onPick={(opt) => handleOrderPick(opt.id)}
                  meta={(opt) => `${opt.customer} · ${opt.date}`}
                  searchText={(opt) => `${opt.name} ${opt.customer}`}
                />
                  {orderHint && <span className={page.hint}>{orderHint}</span>}
                </>
              )}
            </div>

            <div className={page.field}>
              <label className={page.label} htmlFor="sr-customer">
                Customer<span className={page.required}>*</span>
              </label>
              <CustomerPicker
                inputId="sr-customer"
                customers={customers}
                value={customerName}
                selectedId={customerId || null}
                onType={handleCustomerType}
                onPick={(picked) => {
                  setCustomerId(picked.id);
                  setCustomerName(picked.name);
                }}
                onAddNew={(name) => setAddingCustomer(name)}
              />
            </div>

            <div className={page.field}>
              <label className={page.label} htmlFor="sr-date">
                Return Date
              </label>
              <input
                id="sr-date"
                className={page.input}
                type="date"
                value={returnDate}
                onChange={(e) => setReturnDate(e.target.value)}
              />
            </div>

            <div className={page.field}>
              <label className={page.label} htmlFor="sr-reason">
                Reason
              </label>
              <input
                id="sr-reason"
                className={page.input}
                type="text"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Damaged, wrong item, cancelled…"
              />
            </div>

            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="sr-notes">
                Notes
              </label>
              <textarea
                id="sr-notes"
                className={page.textarea}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                rows={2}
              />
            </div>
          </div>
        </section>

        <section className={page.card}>
          <div className={page.cardHeader}>
            <h2 className={page.cardTitle}>Returned Items</h2>
            {/* Against an invoice the lines are the invoice's (2026-12-16): none added. */}
            {!fromInvoice && (
              <button
                type="button"
                className={page.btnSecondary}
                onClick={() => setLines((prev) => [...prev, emptyLine()])}
              >
                <PlusIcon size={15} />
                Add Line
              </button>
            )}
          </div>

          {fromInvoice ? (
            <>
              <p className={page.subtitle}>
                The lines of {pickedInvoice?.invoice_no ?? "the invoice"}. Enter how many of each came
                back; leave 0 for what did not.
              </p>
              <div className={listStyles.tableWrap}>
                <table className={listStyles.table}>
                  <thead>
                    <tr>
                      <th style={{ minWidth: 200 }}>Item</th>
                      <th style={{ width: 110 }}>HSN</th>
                      <th style={{ width: 90, textAlign: "right" }}>Invoiced</th>
                      <th style={{ width: 90, textAlign: "right" }}>Left</th>
                      <th style={{ width: 110 }}>Return qty</th>
                      <th style={{ width: 120, textAlign: "right" }}>Rate</th>
                      <th style={{ width: 70, textAlign: "right" }}>GST %</th>
                      <th style={{ width: 130, textAlign: "right" }}>Credit</th>
                    </tr>
                  </thead>
                  <tbody>
                    {lines.map((line, idx) => {
                      const c = lineCredit(line);
                      const tooMany = line.quantity > (line.left ?? 0);
                      return (
                        <tr key={line.invoice_item_id || idx}>
                          <td>
                            <span className={listStyles.primary}>{line.description}</span>
                          </td>
                          <td>{line.hsn_code || "—"}</td>
                          <td style={{ textAlign: "right" }}>
                            {line.invoiced} {line.unit}
                          </td>
                          <td style={{ textAlign: "right" }}>{line.left}</td>
                          <td>
                            <input
                              className={page.input}
                              type="number"
                              min={0}
                              max={line.left}
                              aria-label={`Return quantity of ${line.description}`}
                              aria-invalid={tooMany || undefined}
                              value={line.quantity}
                              disabled={(line.left ?? 0) === 0}
                              onChange={(e) =>
                                setLines((prev) =>
                                  prev.map((l, i) =>
                                    i === idx
                                      ? { ...l, quantity: Math.max(0, Math.floor(Number(e.target.value) || 0)) }
                                      : l,
                                  ),
                                )
                              }
                            />
                          </td>
                          <td style={{ textAlign: "right" }}>{rupees(line.rate)}</td>
                          <td style={{ textAlign: "right" }}>{Number(line.gst_rate)}</td>
                          <td style={{ textAlign: "right", fontWeight: 600 }}>{rupees(c.total)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </>
          ) : (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <thead>
                  <tr>
                    <th style={{ minWidth: 220 }}>Item</th>
                    <th style={{ minWidth: 200 }}>Description *</th>
                    <th style={{ width: 110 }}>HSN</th>
                    <th style={{ width: 90 }}>Qty *</th>
                    <th style={{ width: 120 }}>Rate</th>
                    <th style={{ width: 90 }}>GST %</th>
                    <th style={{ width: 130, textAlign: "right" }}>Credit</th>
                    <th className={listStyles.actions} />
                  </tr>
                </thead>
                <tbody>
                  {lines.map((line, idx) => (
                    <tr key={idx}>
                      <td>
                        <ItemSearch
                          items={catalogItems}
                          selectedId={line.product_id || null}
                          onPick={(id) => handleCatalogPick(idx, id)}
                          onAddNew={(name) => setAddingItem({ idx, name })}
                          aria-label={`Item row ${String(idx + 1)}`}
                        />
                      </td>
                      <td>
                        <input
                          className={page.input}
                          type="text"
                          required
                          aria-label={`Description of row ${String(idx + 1)}`}
                          value={line.description}
                          onChange={(e) =>
                            setLines((prev) =>
                              prev.map((l, i) => (i === idx ? { ...l, description: e.target.value } : l)),
                            )
                          }
                        />
                      </td>
                      <td>
                        <input
                          className={page.input}
                          type="text"
                          aria-label={`HSN of row ${String(idx + 1)}`}
                          value={line.hsn_code}
                          onChange={(e) =>
                            setLines((prev) =>
                              prev.map((l, i) => (i === idx ? { ...l, hsn_code: e.target.value } : l)),
                            )
                          }
                        />
                      </td>
                      <td>
                        <input
                          className={page.input}
                          type="number"
                          min={1}
                          aria-label={`Quantity of row ${String(idx + 1)}`}
                          value={line.quantity}
                          onChange={(e) =>
                            setLines((prev) =>
                              prev.map((l, i) =>
                                i === idx ? { ...l, quantity: Number(e.target.value) || 1 } : l,
                              ),
                            )
                          }
                        />
                      </td>
                      <td>
                        <input
                          className={page.input}
                          type="number"
                          step="0.01"
                          min={0}
                          aria-label={`Rate of row ${String(idx + 1)}`}
                          value={line.rate}
                          onChange={(e) =>
                            setLines((prev) =>
                              prev.map((l, i) => (i === idx ? { ...l, rate: e.target.value } : l)),
                            )
                          }
                        />
                      </td>
                      <td>
                        <input
                          className={page.input}
                          type="number"
                          step="0.01"
                          min={0}
                          aria-label={`GST of row ${String(idx + 1)}`}
                          value={line.gst_rate}
                          onChange={(e) =>
                            setLines((prev) =>
                              prev.map((l, i) => (i === idx ? { ...l, gst_rate: e.target.value } : l)),
                            )
                          }
                        />
                      </td>
                      <td style={{ textAlign: "right", fontWeight: 600 }}>
                        {rupees(lineCredit(line).total)}
                      </td>
                      <td className={listStyles.actions}>
                        {lines.length > 1 && (
                          <button
                            type="button"
                            className={page.btnSecondary}
                            onClick={() => setLines((prev) => prev.filter((_, i) => i !== idx))}
                            aria-label="Remove line"
                          >
                            <Trash2Icon size={15} />
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* WHAT THE RETURN TAKES OFF (2026-12-16): the credit note it will raise. */}
          <dl
            aria-label="Credit breakdown"
            style={{
              display: "grid",
              gridTemplateColumns: "auto auto",
              justifyContent: "end",
              columnGap: "var(--space-6)",
              rowGap: "var(--space-1)",
              margin: "var(--space-4) 0 0",
            }}
          >
            <dt>Taxable value returned</dt>
            <dd style={{ margin: 0, textAlign: "right" }}>{rupees(credit.taxable)}</dd>
            {interState ? (
              <>
                <dt>IGST</dt>
                <dd style={{ margin: 0, textAlign: "right" }}>{rupees(credit.gst)}</dd>
              </>
            ) : (
              <>
                <dt>CGST</dt>
                <dd style={{ margin: 0, textAlign: "right" }}>{rupees(paise(credit.gst / 2))}</dd>
                <dt>SGST</dt>
                <dd style={{ margin: 0, textAlign: "right" }}>
                  {rupees(paise(credit.gst - paise(credit.gst / 2)))}
                </dd>
              </>
            )}
            {roundOff !== 0 && (
              <>
                <dt>Round off</dt>
                <dd style={{ margin: 0, textAlign: "right" }}>{rupees(roundOff)}</dd>
              </>
            )}
            <dt style={{ fontWeight: 700 }}>Credit (taken off)</dt>
            <dd style={{ margin: 0, textAlign: "right", fontWeight: 700 }}>{rupees(creditTotal)}</dd>
            {pickedInvoice && fromInvoice && (
              <>
                <dt>Invoice total</dt>
                <dd style={{ margin: 0, textAlign: "right" }}>{rupees(pickedInvoice.total)}</dd>
                <dt>After this return</dt>
                <dd style={{ margin: 0, textAlign: "right" }}>
                  {rupees(Math.max(Number(pickedInvoice.total) - creditTotal, 0))}
                </dd>
              </>
            )}
          </dl>
          <p className={page.subtitle}>
            A credit note for this amount is raised when the return is marked received.
          </p>
        </section>
      </form>

      <footer className={page.footer}>
        <button type="submit" form="sales-return-form" className={page.btnPrimary} disabled={saving}>
          {saving ? "Saving…" : existing ? "Save Changes" : "Create Sales Return"}
        </button>
        <button type="button" className={page.btnSecondary} onClick={() => void navigate(back)}>
          Cancel
        </button>
      </footer>

      <CustomerFormDialog
        initialName={addingCustomer}
        onClose={() => setAddingCustomer(null)}
        onSaved={(saved) => {
          setCustomerId(saved.id);
          setCustomerName(saved.name);
          setAddingCustomer(null);
        }}
      />

      {addingItem && (
        <NewItemDialog
          initialName={addingItem.name}
          onClose={() => setAddingItem(null)}
          onSaved={(saved) => {
            const targetIdx = addingItem.idx;
            setLines((prev) =>
              prev.map((l, i) =>
                i !== targetIdx
                  ? l
                  : {
                      ...l,
                      product_id: saved.id,
                      description: saved.name,
                      hsn_code: saved.hsn ?? "",
                      unit: saved.unit ?? "nos",
                      rate: String(saved.base_price ?? 0),
                      gst_rate: String(saved.gst_rate ?? 18),
                    },
              ),
            );
            setAddingItem(null);
          }}
        />
      )}
    </div>
  );
}
