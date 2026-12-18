/**
 * THE LINE ITEMS CARD -- one table for a quote's and a sales order's lines
 * (the owner, 2026-12-02: "bring the line format similar to quotation"), so the
 * two never drift apart:
 *
 *   Item / Description | Qty | Unit | Base (₹) | Margin % | Tax % | Total | 🗑
 *   then Subtotal (taxable), GST and Grand total.
 *
 * Each line's ITEM is searched and picked (name, code or HSN); a name nobody
 * has is offered as "+ Add new item", which opens New Item as a dialog and puts
 * the saved item on that line. A picked item fills its name, sales description,
 * HSN, unit, price and tax; its base price is the catalogue's (read only -- the
 * server's rule too). The DESCRIPTION is optional beside an item; a line with
 * no item needs one (checked by the form that owns the lines).
 *
 * `itemsOnly` (work orders, the owner, 2026-12-03): EVERY LINE IS AN ITEM --
 * one not in the list is added with "+ Add new item", whose dialog already asks
 * Goods or Service -- so the description is only a note, and a TYPE column
 * shows, as plain text, what the item makes the line: a Service item a Service,
 * a Goods item a Part. Nothing on the line chooses it.
 */

import { useServiceAccess } from "../../../../shared/appContext";
import { useState, type ReactNode } from "react";
import { formPageStyles as page } from "@xpredict/ui";

import { UNITS } from "../../items/itemWords";
import { ItemFormDialog } from "../../items/ItemFormDialog";
import type { LineType, ProductPreset, QuotationItem } from "../api/types";
import { SearchPicker } from "../../../../shared/components/SearchPicker";
import styles from "./QuoteForm.module.css";

/** A new, empty line. */
export function emptyLine(): QuotationItem {
  return {
    id: window.crypto.randomUUID(),
    product_id: null,
    item_name: "",
    description: "",
    hsn: "",
    unit: "nos",
    base_price: 0,
    margin: 0,
    gst_rate: 18,
    quantity: 1,
  };
}

/** A picked item's type on a work order line: a Service item is a Service, else a Part. */
export function lineTypeOf(preset: Pick<ProductPreset, "item_type">): LineType {
  return preset.item_type === "SERVICE" ? "SERVICE" : "PART";
}

/** Taxable, GST and grand totals of some lines. */
export function lineTotals(lines: readonly QuotationItem[]) {
  const taxable = lines.reduce(
    (sum, l) => sum + l.quantity * l.base_price * (1 + l.margin / 100),
    0,
  );
  const tax = lines.reduce(
    (sum, l) => sum + l.quantity * l.base_price * (1 + l.margin / 100) * (l.gst_rate / 100),
    0,
  );
  return { taxable, tax, grand: taxable + tax };
}

interface LineItemsCardProps {
  lines: QuotationItem[];
  onChange: (update: (current: QuotationItem[]) => QuotationItem[]) => void;
  /** Sellable items to pick from. */
  products: ProductPreset[] | undefined;
  /** Prefix for the pickers' ids ("quote-item", "so-item"). */
  idPrefix: string;
  /** Field-error wiring of the owning form, keyed like the server ("items.0.quantity"). */
  invalid?: (key: string) => Record<string, unknown>;
  message?: (key: string) => ReactNode;
  /** The card's heading: "Line Items", or a work order's "Services & parts". */
  title?: string;
  /** Work orders: every line is an item, and the Service / Part column shows. */
  itemsOnly?: boolean;
  /**
   * Drawn INSIDE another card (a schedule's Work order template, 2026-12-07):
   * no card frame of its own, so there is no card within a card.
   */
  embedded?: boolean;
}

const NO_ERROR = () => ({});
const NO_MESSAGE = () => null;

export function LineItemsCard({
  lines,
  onChange,
  products,
  idPrefix,
  invalid = NO_ERROR,
  message = NO_MESSAGE,
  title = "Line Items",
  itemsOnly = false,
  embedded = false,
}: LineItemsCardProps) {
  const canAddItem = useServiceAccess().can("dms.item.create");
  const [itemTyped, setItemTyped] = useState<Record<string, string>>({});
  const [newItemFor, setNewItemFor] = useState<{ lineId: string; name: string } | null>(null);

  const change = (lineId: string, patch: Partial<QuotationItem>) =>
    onChange((current) => current.map((l) => (l.id === lineId ? { ...l, ...patch } : l)));

  const itemNameOf = (line: QuotationItem) =>
    line.item_name || products?.find((p) => p.id === line.product_id)?.name || "";

  /** Put an item on a line: its name, sales description, HSN, unit, price and tax. */
  const applyItem = (preset: ProductPreset, lineId: string) => {
    change(lineId, {
      product_id: preset.id,
      item_name: preset.name,
      description: preset.sales_description ?? "",
      hsn: preset.hsn,
      unit: preset.unit ?? "nos",
      // The base price is the catalogue's; the margin typed on the line stays.
      base_price: Number(preset.base_price),
      gst_rate: Number(preset.gst_rate),
      ...(itemsOnly ? { line_type: lineTypeOf(preset) } : {}),
    });
    setItemTyped((current) => {
      const rest = { ...current };
      delete rest[lineId];
      return rest;
    });
  };

  /** Typing searches; an exact name picks that item; anything else frees the line. */
  const typeItem = (line: QuotationItem, text: string) => {
    setItemTyped((current) => ({ ...current, [line.id]: text }));
    const match = products?.find((p) => p.name.trim().toLowerCase() === text.trim().toLowerCase());
    if (match) applyItem(match, line.id);
    else if (line.product_id) change(line.id, { product_id: null, item_name: "" });
  };

  const number = (value: string, whole = false) =>
    value === "" ? 0 : (whole ? parseInt(value) : parseFloat(value)) || 0;
  const totals = lineTotals(lines);
  const rupees = (n: number) => n.toLocaleString("en-IN", { minimumFractionDigits: 2 });

  return (
    <div className={embedded ? styles.embedded : page.card}>
      <div className={page.cardHeader}>
        <h3 className={page.cardTitle}>{title}</h3>
        <button
          type="button"
          className={page.btnSecondary}
          onClick={() => onChange((current) => [...current, emptyLine()])}
        >
          + Add Item
        </button>
      </div>

      <div className={styles.tableWrapper}>
        <table className={styles.itemsTable}>
          <thead>
            <tr>
              <th>Item / Description</th>
              {itemsOnly && <th style={{ width: "90px" }}>Type</th>}
              <th style={{ width: "80px" }}>Qty</th>
              <th style={{ width: "90px" }}>Unit</th>
              <th style={{ width: "120px" }}>Base (₹)</th>
              <th style={{ width: "80px" }}>Margin %</th>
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
                    {/* DMS -> Items: every sellable item (the server sends only
                        active items with sales information on). */}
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
                        [p.item_code, `₹${Number(p.base_price).toLocaleString("en-IN")}`]
                          .filter(Boolean)
                          .join(" · ")
                      }
                      searchText={(p) => [p.item_code, p.hsn].filter(Boolean).join(" ")}
                      noun={{ one: "item", many: "items" }}
                      inputId={`${idPrefix}-${String(index)}`}
                      ariaLabel={`Item on line ${String(index + 1)}`}
                      emptyHint={
                        itemsOnly
                          ? "Pick an item, or type its name to add a new one."
                          : "Pick an item, or leave it and type a description."
                      }
                    />
                    <input
                      className={styles.input}
                      {...invalid(`items.${index}.description`)}
                      aria-label={`Description on line ${String(index + 1)}`}
                      value={line.description}
                      onChange={(e) => change(line.id, { description: e.target.value })}
                      placeholder={
                        itemsOnly
                          ? "Note (optional)"
                          : line.product_id
                            ? "Description (optional)"
                            : "Description"
                      }
                    />
                    {message(`items.${index}.description`)}
                  </div>
                </td>
                {itemsOnly && (
                  <td>
                    {/* The item's: plain text, nothing to choose (2026-12-03). */}
                    <span aria-label={`Type of line ${String(index + 1)}`}>
                      {line.product_id ? (line.line_type === "PART" ? "Part" : "Service") : "—"}
                    </span>
                  </td>
                )}
                <td>
                  <input
                    required
                    type="number"
                    min="1"
                    className={styles.input}
                    {...invalid(`items.${index}.quantity`)}
                    aria-label={`Quantity of line ${String(index + 1)}`}
                    value={line.quantity === 0 ? "" : line.quantity}
                    placeholder="1"
                    onChange={(e) => change(line.id, { quantity: number(e.target.value, true) })}
                  />
                  {message(`items.${index}.quantity`)}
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
                    className={styles.input}
                    {...invalid(`items.${index}.base_price`)}
                    aria-label={`Base price of line ${String(index + 1)}`}
                    value={line.base_price === 0 ? "" : line.base_price}
                    placeholder="0"
                    readOnly={Boolean(line.product_id)}
                    style={
                      line.product_id
                        ? { background: "var(--color-surface-2, #f1f5f9)", cursor: "not-allowed" }
                        : undefined
                    }
                    title={
                      line.product_id
                        ? "Base price comes from the product catalogue and cannot be changed here"
                        : undefined
                    }
                    onChange={(e) => change(line.id, { base_price: number(e.target.value) })}
                  />
                  {message(`items.${index}.base_price`)}
                </td>
                <td>
                  <input
                    type="number"
                    min="0"
                    className={styles.input}
                    aria-label={`Margin of line ${String(index + 1)}`}
                    value={line.margin === 0 ? "" : line.margin}
                    placeholder="0"
                    onChange={(e) => change(line.id, { margin: number(e.target.value) })}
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
                <td style={{ textAlign: "right", fontWeight: 600 }}>
                  {(
                    line.quantity *
                    line.base_price *
                    (1 + line.margin / 100) *
                    (1 + line.gst_rate / 100)
                  ).toLocaleString("en-IN", { maximumFractionDigits: 2 })}
                </td>
                <td>
                  <button
                    type="button"
                    className={styles.btnIconDanger}
                    aria-label={`Remove line ${String(index + 1)}`}
                    onClick={() => onChange((current) => current.filter((l) => l.id !== line.id))}
                    disabled={lines.length === 1}
                  >
                    <TrashIcon />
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
          <span>Grand total</span>
          <span>₹ {rupees(totals.grand)}</span>
        </div>
      </div>

      <ItemFormDialog
        initialName={newItemFor?.name ?? null}
        onClose={() => setNewItemFor(null)}
        onSaved={(saved) => {
          if (newItemFor) applyItem(saved, newItemFor.lineId);
          setNewItemFor(null);
        }}
      />
    </div>
  );
}

/** The line table's remove icon (also the service report's lines, 2026-12-09). */
export function TrashIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <path d="M3 6h18" />
      <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
    </svg>
  );
}
