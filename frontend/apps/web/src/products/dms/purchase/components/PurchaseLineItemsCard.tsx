import { useState } from "react";
import { useServiceAccess } from "../../../../shared/appContext";
import { createPortal } from "react-dom";
import { Trash2Icon } from "lucide-react";
import { formPageStyles as page } from "@xpredict/ui";

import { UNITS } from "../../items/itemWords";
import { ItemFormDialog } from "../../items/ItemFormDialog";
import type { ProductPreset } from "../../sales/api/types";
import { SearchPicker } from "../../../../shared/components/SearchPicker";
import styles from "../../sales/components/QuoteForm.module.css";

export interface PurchaseLineDraft {
  id: string;
  product_id: string | null;
  item_name: string;
  description: string;
  hsn_code: string;
  unit: string;
  quantity: number;
  rate: number;
  gst_rate: number;
}

export function emptyPurchaseLine(): PurchaseLineDraft {
  return {
    id: window.crypto.randomUUID(),
    product_id: null,
    item_name: "",
    description: "",
    hsn_code: "",
    unit: "nos",
    quantity: 1,
    rate: 0,
    gst_rate: 18,
  };
}

/** What a line takes from a picked item. */
export function lineFromItem(preset: ProductPreset): Omit<PurchaseLineDraft, "id" | "quantity"> {
  return {
    product_id: preset.id,
    item_name: preset.name,
    description: preset.sales_description ?? "",
    hsn_code: preset.hsn || "",
    unit: preset.unit ?? "nos",
    rate: Number(preset.base_price) || 0,
    gst_rate: Number(preset.gst_rate) || 18,
  };
}

export function purchaseLineTotals(lines: readonly PurchaseLineDraft[]) {
  const taxable = lines.reduce((sum, l) => sum + l.quantity * l.rate, 0);
  const tax = lines.reduce((sum, l) => sum + l.quantity * l.rate * (l.gst_rate / 100), 0);
  return { taxable, tax, grand: Math.round(taxable + tax) };
}

interface PurchaseLineItemsCardProps {
  lines: PurchaseLineDraft[];
  onChange: (update: (current: PurchaseLineDraft[]) => PurchaseLineDraft[]) => void;
  products: ProductPreset[] | undefined;
  /** The card's heading: "Items" (the owner, 2026-12-15: not "Line Items"). */
  title?: string;
}

export function PurchaseLineItemsCard({
  lines,
  onChange,
  products,
  title = "Items",
}: PurchaseLineItemsCardProps) {
  // Open in Accounts / SMS (no permissions outside DMS yet, the owner 2026-12-16).
  const canAddItem = useServiceAccess().can("dms.item.create");
  const [itemTyped, setItemTyped] = useState<Record<string, string>>({});
  const [newItemFor, setNewItemFor] = useState<{ lineId: string; name: string } | null>(null);

  const change = (lineId: string, patch: Partial<PurchaseLineDraft>) =>
    onChange((current) => current.map((l) => (l.id === lineId ? { ...l, ...patch } : l)));

  const itemNameOf = (line: PurchaseLineDraft) =>
    line.item_name || products?.find((p) => p.id === line.product_id)?.name || "";

  const applyItem = (preset: ProductPreset, lineId: string) => {
    change(lineId, lineFromItem(preset));
    setItemTyped((current) => {
      const rest = { ...current };
      delete rest[lineId];
      return rest;
    });
  };

  const typeItem = (line: PurchaseLineDraft, text: string) => {
    setItemTyped((current) => ({ ...current, [line.id]: text }));
    const match = products?.find((p) => p.name.trim().toLowerCase() === text.trim().toLowerCase());
    if (match) {
      applyItem(match, line.id);
    } else {
      change(line.id, { product_id: null, item_name: text });
    }
  };

  const number = (value: string, whole = false) =>
    value === "" ? 0 : (whole ? parseInt(value, 10) : parseFloat(value)) || 0;

  const totals = purchaseLineTotals(lines);
  const rupees = (n: number) => n.toLocaleString("en-IN", { minimumFractionDigits: 2 });

  return (
    <div className={page.card}>
      <div className={page.cardHeader}>
        <h2 className={page.cardTitle}>{title}</h2>
        <button
          type="button"
          className={page.btnSecondary}
          onClick={() => onChange((current) => [...current, emptyPurchaseLine()])}
        >
          + Add Item
        </button>
      </div>

      <div className={styles.tableWrapper}>
        <table className={styles.itemsTable}>
          <thead>
            <tr>
              <th>Item / Description</th>
              <th style={{ width: "80px" }}>Qty</th>
              <th style={{ width: "90px" }}>Unit</th>
              <th style={{ width: "120px" }}>Rate (₹)</th>
              <th style={{ width: "80px" }}>Tax %</th>
              <th style={{ width: "120px", textAlign: "right" }}>Total</th>
              <th style={{ width: "40px" }}></th>
            </tr>
          </thead>
          <tbody>
            {lines.map((line, index) => (
              <tr key={line.id}>
                <td>
                  <div style={{ display: "flex", gap: "8px", flexDirection: "column" }}>
                    <SearchPicker
                      items={products}
                      value={itemTyped[line.id] ?? itemNameOf(line)}
                      selectedId={line.product_id}
                      onType={(text) => typeItem(line, text)}
                      onPick={(picked) => applyItem(picked, line.id)}
                      onAddNew={
                        canAddItem ? (name) => setNewItemFor({ lineId: line.id, name }) : undefined
                      }
                      meta={(p) =>
                        [p.item_code, p.hsn ? `HSN ${p.hsn}` : "", `₹${Number(p.base_price).toLocaleString("en-IN")}`]
                          .filter(Boolean)
                          .join(" · ")
                      }
                      searchText={(p) => [p.item_code, p.hsn].filter(Boolean).join(" ")}
                      noun={{ one: "item", many: "items" }}
                      inputId={`po-item-${String(index)}`}
                      ariaLabel={`Item on line ${String(index + 1)}`}
                      emptyHint="Search catalog item by name, code, or HSN."
                    />
                    <input
                      className={styles.input}
                      aria-label={`Description on line ${String(index + 1)}`}
                      value={line.description}
                      onChange={(e) => change(line.id, { description: e.target.value })}
                      placeholder={line.product_id ? "Description (optional)" : "Description"}
                    />
                  </div>
                </td>
                <td>
                  <input
                    required
                    type="number"
                    min="1"
                    className={styles.input}
                    aria-label={`Quantity of line ${String(index + 1)}`}
                    value={line.quantity === 0 ? "" : line.quantity}
                    placeholder="1"
                    onChange={(e) => change(line.id, { quantity: number(e.target.value, true) })}
                  />
                </td>
                <td>
                  <select
                    className={styles.select}
                    aria-label={`Unit of line ${String(index + 1)}`}
                    value={line.unit || ""}
                    onChange={(e) => change(line.id, { unit: e.target.value })}
                  >
                    {!line.unit && <option value="">—</option>}
                    {UNITS.map((unit) => (
                      <option key={unit} value={unit}>
                        {unit}
                      </option>
                    ))}
                  </select>
                </td>
                <td>
                  <input
                    required
                    type="number"
                    min="0"
                    step="0.01"
                    className={styles.input}
                    aria-label={`Rate of line ${String(index + 1)}`}
                    value={line.rate === 0 ? "" : line.rate}
                    placeholder="0"
                    onChange={(e) => change(line.id, { rate: number(e.target.value) })}
                  />
                </td>
                <td>
                  <input
                    type="number"
                    min="0"
                    max="100"
                    className={styles.input}
                    aria-label={`Tax of line ${String(index + 1)}`}
                    value={line.gst_rate === 0 ? "" : line.gst_rate}
                    placeholder="0"
                    onChange={(e) => change(line.id, { gst_rate: number(e.target.value) })}
                  />
                </td>
                <td className={styles.lineTotal}>
                  ₹{rupees(line.quantity * line.rate * (1 + line.gst_rate / 100))}
                </td>
                <td>
                  <button
                    type="button"
                    className={styles.btnIconDanger}
                    aria-label={`Remove line ${String(index + 1)}`}
                    disabled={lines.length === 1}
                    onClick={() => onChange((current) => current.filter((l) => l.id !== line.id))}
                  >
                    <Trash2Icon size={14} aria-hidden="true" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className={styles.totals}>
        <div className={styles.totalRow}>
          <span>Subtotal (taxable)</span>
          <span>₹ {rupees(totals.taxable)}</span>
        </div>
        <div className={styles.totalRow}>
          <span>GST</span>
          <span>₹ {rupees(totals.tax)}</span>
        </div>
        <div className={`${styles.totalRow} ${styles.grandTotal}`}>
          <span>Grand Total</span>
          <span>₹ {rupees(totals.grand)}</span>
        </div>
      </div>

      {createPortal(
        <ItemFormDialog
          initialName={newItemFor?.name ?? null}
          onClose={() => setNewItemFor(null)}
          onSaved={(saved) => {
            if (newItemFor) {
              applyItem(
                {
                  id: saved.id,
                  name: saved.name,
                  item_code: saved.item_code,
                  hsn: saved.hsn,
                  unit: saved.unit,
                  base_price: Number(saved.base_price),
                  gst_rate: Number(saved.gst_rate),
                  sales_description: saved.sales_description,
                },
                newItemFor.lineId,
              );
            }
            setNewItemFor(null);
          }}
        />,
        document.body,
      )}
    </div>
  );
}
