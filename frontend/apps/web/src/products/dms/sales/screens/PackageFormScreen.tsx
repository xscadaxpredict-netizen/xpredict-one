import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import { safeBack } from "../quoteFormPath";
import type { PackableOrder } from "../api/types";
import { useCustomers } from "../hooks/useEnquiries";
import { useCreatePackage, usePackableOrders } from "../hooks/usePackages";
import { CustomerPicker } from "../components/CustomerPicker";
import { longDate } from "../components/salesWords";
import styles from "../components/QuoteForm.module.css";

function today(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

export function PackageFormScreen({
  packagesPath: customPackagesPath,
}: {
  packagesPath?: string;
} = {}) {
  const { membership } = useShellContext();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const packagesPath = customPackagesPath ?? `/${membership.org_slug}/inventory/logistics/packages`;
  const rawBack = search.get("back");
  const back = customPackagesPath
    ? rawBack && rawBack.startsWith(`/${membership.org_slug}/`) && !rawBack.startsWith("//")
      ? rawBack
      : packagesPath
    : rawBack
      ? safeBack(rawBack, membership.org_slug)
      : packagesPath;
  const prefillOrderId = search.get("order") ?? "";

  const [customerId, setCustomerId] = useState<string | null>(null);
  const [customerSearch, setCustomerSearch] = useState("");
  const [selectedOrderId, setSelectedOrderId] = useState(prefillOrderId);
  const [packageDate, setPackageDate] = useState(today);
  const [shippingAddress, setShippingAddress] = useState("");
  const [notes, setNotes] = useState("");
  const [qtyMap, setQtyMap] = useState<Record<string, string>>({});
  const [error, setError] = useState("");

  const { data: customers = [] } = useCustomers();
  const { data: packableOrders = [], isFetching: loadingOrders } = usePackableOrders(
    customerId ?? undefined,
    Boolean(customerId || prefillOrderId),
  );
  const createPkg = useCreatePackage();

  const selectedOrder: PackableOrder | null = useMemo(
    () => packableOrders.find((o) => o.id === selectedOrderId) ?? null,
    [packableOrders, selectedOrderId],
  );

  // If opened from Sales Orders (?order=...), prefill customer once packableOrders loads.
  useEffect(() => {
    if (!prefillOrderId || customerId || packableOrders.length === 0) return;
    const match = packableOrders.find((o) => o.id === prefillOrderId);
    if (match) {
      if (match.customer_id) setCustomerId(match.customer_id);
      setCustomerSearch(match.customer_name);
      setSelectedOrderId(match.id);
    }
  }, [prefillOrderId, customerId, packableOrders]);

  // Pre-fill Ship To and remaining quantities whenever the chosen Sales Order changes.
  useEffect(() => {
    if (!selectedOrder) return;
    setShippingAddress(selectedOrder.shipping_address || selectedOrder.billing_address || "");
    const initialQty: Record<string, string> = {};
    for (const line of selectedOrder.lines) {
      if (line.remaining_qty > 0) {
        initialQty[line.order_item_id] = String(line.remaining_qty);
      }
    }
    setQtyMap(initialQty);
    setError("");
  }, [selectedOrder]);

  const packAllRemaining = () => {
    if (!selectedOrder) return;
    const next: Record<string, string> = {};
    for (const line of selectedOrder.lines) {
      if (line.remaining_qty > 0) next[line.order_item_id] = String(line.remaining_qty);
    }
    setQtyMap(next);
    setError("");
  };

  const totalToPack = useMemo(() => {
    if (!selectedOrder) return 0;
    return selectedOrder.lines.reduce(
      (sum, line) => sum + (parseInt(qtyMap[line.order_item_id] ?? "0", 10) || 0),
      0,
    );
  }, [selectedOrder, qtyMap]);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setError("");
    if (!selectedOrder) {
      setError("Select a customer and sales order to pack.");
      return;
    }

    const lines = selectedOrder.lines
      .map((line) => ({
        order_item_id: line.order_item_id,
        description: line.description,
        remaining: line.remaining_qty,
        quantity: parseInt(qtyMap[line.order_item_id] ?? "0", 10) || 0,
      }))
      .filter((l) => l.quantity > 0);

    if (lines.length === 0) {
      setError("Enter quantity to pack for at least one item.");
      return;
    }
    const over = lines.find((l) => l.quantity > l.remaining);
    if (over) {
      setError(`Cannot pack ${over.quantity} of ${over.description}; only ${over.remaining} remaining.`);
      return;
    }

    createPkg.mutate(
      {
        order_id: selectedOrder.id,
        package_date: packageDate,
        shipping_address: shippingAddress.trim(),
        notes: notes.trim(),
        lines: lines.map(({ order_item_id, quantity }) => ({ order_item_id, quantity })),
      },
      {
        onSuccess: (created) => void navigate(`${packagesPath}/${created.id}?print=1`),
        onError: (err) => setError(apiErrorMessage(err, "Could not create package.")),
      },
    );
  };

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button
            type="button"
            className={page.back}
            onClick={() => void navigate(back)}
            aria-label="Back"
          >
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>New Package</h1>
            <p className={page.subtitle}>
              {selectedOrder
                ? `${selectedOrder.order_no} · ${selectedOrder.customer_name}`
                : "Select a customer and sales order to create a package slip"}
            </p>
          </div>
        </div>
      </header>

      <form id="package-form" onSubmit={submit} className={`${page.body} ${styles.form}`} noValidate>
        {error && (
          <div className={styles.errorSummary} role="alert">
            <p>{error}</p>
          </div>
        )}

        <section className={page.card} aria-labelledby="package-order-title">
          <h2 id="package-order-title" className={page.cardTitle}>
            Customer &amp; Sales Order
          </h2>
          <div className={styles.grid2}>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="package-customer">
                Customer
              </label>
              <CustomerPicker
                inputId="package-customer"
                customers={customers}
                value={customerSearch}
                selectedId={customerId}
                disabled={Boolean(prefillOrderId)}
                onType={(name) => {
                  setCustomerSearch(name);
                  if (!name.trim()) {
                    setCustomerId(null);
                    setSelectedOrderId("");
                    setQtyMap({});
                  }
                }}
                onPick={(picked) => {
                  setCustomerId(picked.id);
                  setCustomerSearch(picked.name);
                  setSelectedOrderId("");
                  setQtyMap({});
                  setError("");
                }}
              />
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="package-order">
                Sales Order
              </label>
              <select
                id="package-order"
                className={styles.select}
                value={selectedOrderId}
                disabled={Boolean(prefillOrderId) || !customerId || loadingOrders}
                onChange={(e) => setSelectedOrderId(e.target.value)}
              >
                <option value="">
                  {loadingOrders
                    ? "Loading sales orders..."
                    : !customerId
                      ? "Select a customer first"
                      : packableOrders.length === 0
                        ? "No packable sales orders"
                        : "Select a sales order..."}
                </option>
                {packableOrders.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.order_no} ({longDate(o.order_date)})
                  </option>
                ))}
              </select>
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="package-date">
                Package Date
              </label>
              <input
                id="package-date"
                type="date"
                className={styles.input}
                value={packageDate}
                onChange={(e) => setPackageDate(e.target.value || today())}
              />
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="package-ship-to">
                Ship To Address
              </label>
              <textarea
                id="package-ship-to"
                className={styles.textarea}
                rows={2}
                value={shippingAddress}
                onChange={(e) => setShippingAddress(e.target.value)}
                placeholder="Pre-filled from sales order"
              />
            </div>
          </div>
        </section>

        <section className={page.card} aria-labelledby="package-items-title">
          <div className={page.cardHeader}>
            <h2 id="package-items-title" className={page.cardTitle}>
              Items to Pack
            </h2>
            {selectedOrder && (
              <button type="button" className={page.btnSecondary} onClick={packAllRemaining}>
                Pack all remaining
              </button>
            )}
          </div>

          {!selectedOrder && (
            <p className={page.subtitle}>
              Pick a customer and sales order above to see its items and remaining quantities.
            </p>
          )}

          {selectedOrder && (
            <>
              <div className={styles.tableWrapper}>
                <table className={styles.itemsTable}>
                  <thead>
                    <tr>
                      <th>Item / Description</th>
                      <th style={{ width: "90px" }}>Unit</th>
                      <th style={{ width: "100px", textAlign: "right" }}>Ordered</th>
                      <th style={{ width: "110px", textAlign: "right" }}>Packed</th>
                      <th style={{ width: "110px", textAlign: "right" }}>Remaining</th>
                      <th style={{ width: "150px", textAlign: "right" }}>Qty to Pack</th>
                    </tr>
                  </thead>
                  <tbody>
                    {selectedOrder.lines.map((line) => (
                      <tr key={line.order_item_id}>
                        <td>
                          <div>{line.description}</div>
                          {line.hsn_code && (
                            <div style={{ fontSize: "0.75rem", color: "#64748b" }}>
                              HSN {line.hsn_code}
                            </div>
                          )}
                        </td>
                        <td>{line.unit || "—"}</td>
                        <td style={{ textAlign: "right" }}>{line.ordered_qty}</td>
                        <td style={{ textAlign: "right" }}>{line.packed_qty}</td>
                        <td style={{ textAlign: "right", fontWeight: 600 }}>
                          {line.remaining_qty}
                        </td>
                        <td style={{ textAlign: "right" }}>
                          <input
                            type="number"
                            min="0"
                            max={line.remaining_qty}
                            step="1"
                            disabled={line.remaining_qty === 0}
                            aria-label={`Qty to pack for ${line.description}`}
                            className={styles.input}
                            style={{ textAlign: "right" }}
                            value={qtyMap[line.order_item_id] ?? ""}
                            onChange={(e) => {
                              setQtyMap((prev) => ({
                                ...prev,
                                [line.order_item_id]: e.target.value,
                              }));
                              setError("");
                            }}
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className={styles.totals}>
                <div className={`${styles.totalRow} ${styles.grandTotal}`}>
                  <span>Total Qty to Pack</span>
                  <span>{totalToPack}</span>
                </div>
              </div>
            </>
          )}
        </section>

        <section className={page.card} aria-labelledby="package-notes-title">
          <h2 id="package-notes-title" className={page.cardTitle}>
            Packing Notes
          </h2>
          <textarea
            className={styles.textarea}
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Box count, weight, handling instructions..."
          />
        </section>
      </form>

      <footer className={page.footer}>
        <div className={styles.footerActions}>
          <button type="button" className={page.btnSecondary} onClick={() => void navigate(back)}>
            Cancel
          </button>
          <button
            type="submit"
            form="package-form"
            className={page.btnPrimary}
            disabled={createPkg.isPending || !selectedOrder}
          >
            {createPkg.isPending ? "Saving..." : "Save & Print Slip"}
          </button>
        </div>
      </footer>
    </div>
  );
}
