/**
 * NEW / EDIT STOCK ADJUSTMENT (Step 1, 2026-12-22), its own page like New Bill.
 *
 *   date · reason · reference
 *   lines: item · on hand · new quantity OR change (either fills the other) · cost · value
 *   notes
 *   [Post] [Save as draft]; once posted, [Save changes]
 *
 * Valued at each item's cost price (the owner: no average cost). A decrease larger than
 * the stock on hand is refused by the server; the form warns first. A posted
 * adjustment may still be edited (2026-12-24): stock moves by the difference.
 */

import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon, Trash2Icon } from "lucide-react";
import { formPageStyles as page } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { apiErrorMessage } from "../../../shared/api/errorMessage";
import { SearchPicker } from "../../../shared/components/SearchPicker";
import { rupees } from "../../dms/sales/components/salesWords";
import type { AdjustmentReason } from "../api/stock";
import { money, signed, today, whole } from "../components/stockWords";
import {
  useAdjustment,
  useReasons,
  useSaveAdjustment,
  useStockOnHand,
} from "../hooks/useStock";
import quote from "../../dms/sales/components/QuoteForm.module.css";
import styles from "../components/Inventory.module.css";

interface Line {
  key: number;
  itemId: string;
  /** What is typed: the change (+/-) ... */
  change: string;
  /** ... or the new quantity; each fills the other. Kept only while it is typed in. */
  newQty: string;
  /** What is typed in the item search while nothing is picked. */
  typed?: string;
}

const DIRECTION_HINT: Record<AdjustmentReason["direction"], string> = {
  INCREASE: "This reason only adds stock.",
  DECREASE: "This reason only takes stock out.",
  BOTH: "Stock can go up or down.",
};

let nextKey = 1;
const blankLine = (): Line => ({ key: nextKey++, itemId: "", change: "", newQty: "" });

export function AdjustmentFormScreen() {
  const { membership } = useShellContext();
  const { adjustmentId = "" } = useParams<{ adjustmentId: string }>();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const listPath = `/${membership.org_slug}/inventory/stock/adjustments`;
  const back = params.get("back") ?? listPath;

  const stock = useStockOnHand();
  const reasons = useReasons();
  const existing = useAdjustment(adjustmentId);
  const save = useSaveAdjustment();

  const [date, setDate] = useState(today());
  const [reasonId, setReasonId] = useState("");
  const [reference, setReference] = useState("");
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState<Line[]>([blankLine()]);
  const [error, setError] = useState<string | null>(null);
  const loaded = useRef(false);
  const bannerRef = useRef<HTMLParagraphElement>(null);

  // Editing: fill the form once.
  useEffect(() => {
    if (!existing.data || loaded.current) return;
    loaded.current = true;
    setDate(existing.data.adjustment_date);
    setReasonId(existing.data.reason);
    setReference(existing.data.reference);
    setNotes(existing.data.notes);
    setLines(
      existing.data.lines.map((line) => ({
        key: nextKey++,
        itemId: line.item,
        change: String(line.quantity),
        newQty: "",
      })),
    );
  }, [existing.data]);

  const byId = useMemo(
    () => new Map((stock.data?.items ?? []).map((row) => [row.item_id, row])),
    [stock.data],
  );
  const activeReasons = (reasons.data ?? []).filter(
    (r) => r.is_active || r.id === existing.data?.reason,
  );
  const reason = activeReasons.find((r) => r.id === reasonId);

  // A posted adjustment already changed stock: what it is judged against is the stock
  // BEFORE it, so the same numbers show as when it was made.
  const posted = existing.data?.status === "POSTED";
  const alreadyMoved = (itemId: string) =>
    posted ? (existing.data?.lines.find((l) => l.item === itemId)?.quantity ?? 0) : 0;
  const onHandOf = (itemId: string) => (byId.get(itemId)?.on_hand ?? 0) - alreadyMoved(itemId);
  const changeOf = (line: Line): number | null => {
    if (line.change.trim() !== "" && /^[-+]?\d+$/.test(line.change.trim()))
      return Number(line.change.trim());
    return null;
  };

  const setLine = (key: number, patch: Partial<Line>) => {
    setError(null);
    setLines((current) => current.map((l) => (l.key === key ? { ...l, ...patch } : l)));
  };

  const typeChange = (line: Line, value: string) =>
    setLine(line.key, { change: value, newQty: "" });

  const typeNewQty = (line: Line, value: string) => {
    const n = /^\d+$/.test(value.trim()) ? Number(value.trim()) : null;
    setLine(line.key, {
      newQty: value,
      change: n === null || !line.itemId ? "" : String(n - onHandOf(line.itemId)),
    });
  };

  const newQtyOf = (line: Line): string => {
    const change = changeOf(line);
    if (line.newQty || change === null || !byId.has(line.itemId)) return line.newQty;
    return String(onHandOf(line.itemId) + change);
  };

  const pickerItems = (stock.data?.items ?? []).map((row) => ({
    id: row.item_id,
    name: row.name,
    code: row.item_code,
    unit: row.unit,
    onHand: row.on_hand,
  }));
  const totalQty = lines.reduce((sum, line) => sum + (changeOf(line) ?? 0), 0);

  const totalValue = lines.reduce((sum, line) => {
    const change = changeOf(line);
    const row = byId.get(line.itemId);
    return change === null || !row ? sum : sum + change * Number(row.cost_price);
  }, 0);

  const submit = (post: boolean) => (event?: FormEvent) => {
    event?.preventDefault();
    const filled = lines.filter((l) => l.itemId);
    const problem = (() => {
      if (!reasonId) return "Pick a reason.";
      if (filled.length === 0) return "Add at least one item.";
      const seen = new Set<string>();
      for (const line of filled) {
        const row = byId.get(line.itemId);
        const name = row?.name ?? "an item";
        if (seen.has(line.itemId)) return `“${name}” is on the adjustment twice.`;
        seen.add(line.itemId);
        const change = changeOf(line);
        if (change === null || change === 0)
          return `Give a change for “${name}”: a whole number, more or less than 0.`;
        if (reason?.direction === "INCREASE" && change < 0) return `“${reason.name}” only adds stock.`;
        if (reason?.direction === "DECREASE" && change > 0)
          return `“${reason.name}” only takes stock out.`;
        if (post && change < 0 && -change > onHandOf(line.itemId))
          return posted
            ? `“${name}” has ${whole(row?.on_hand ?? 0)} in stock now. This would take it below 0.`
            : `Only ${whole(onHandOf(line.itemId))} of “${name}” in stock.`;
      }
      return null;
    })();
    if (problem) {
      setError(problem);
      requestAnimationFrame(() => bannerRef.current?.scrollIntoView({ block: "start" }));
      return;
    }
    save.mutate(
      {
        id: adjustmentId || undefined,
        input: {
          reason_id: reasonId,
          adjustment_date: date,
          reference,
          notes,
          post,
          lines: filled.map((l) => ({ item_id: l.itemId, quantity: changeOf(l) ?? 0 })),
        },
      },
      {
        onSuccess: (saved) => void navigate(`${listPath}/${saved.id}`),
        onError: (e) => {
          setError(apiErrorMessage(e, "The adjustment was not saved. Please try again."));
          requestAnimationFrame(() => bannerRef.current?.scrollIntoView({ block: "start" }));
        },
      },
    );
  };

  const isVoid = existing.data?.status === "VOID";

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
            <h1 className={page.title}>
              {adjustmentId ? `Edit ${existing.data?.adjustment_no ?? "Adjustment"}` : "New Stock Adjustment"}
            </h1>
            <p className={page.subtitle}>
              Damage, loss, found stock or a count difference. Valued at each item's cost price.
            </p>
          </div>
        </div>
      </header>

      <form id="adjustment-form" className={page.body} onSubmit={submit(true)} noValidate>
        {isVoid && (
          <p className={page.notice}>This adjustment is void and cannot be edited.</p>
        )}
        {posted && (
          <p className={page.notice}>
            This adjustment has already changed stock. Saving corrects stock by the difference, and
            the Stock Ledger shows the correction.
          </p>
        )}
        {error && (
          <p ref={bannerRef} className={page.banner} role="alert">
            {error}
          </p>
        )}

        <section className={page.card} aria-labelledby="adj-card-details">
          <h2 id="adj-card-details" className={page.cardTitle}>
            Adjustment
          </h2>
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="adj-date">
                Date<span className={page.required}>*</span>
              </label>
              <input
                id="adj-date"
                type="date"
                className={page.input}
                value={date}
                onChange={(e) => setDate(e.target.value)}
              />
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="adj-reason">
                Reason<span className={page.required}>*</span>
              </label>
              <select
                id="adj-reason"
                className={page.select}
                value={reasonId}
                onChange={(e) => {
                  setReasonId(e.target.value);
                  setError(null);
                }}
              >
                <option value="">Pick a reason</option>
                {activeReasons.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}
                  </option>
                ))}
              </select>
              <p className={page.hint}>
                {reason ? DIRECTION_HINT[reason.direction] : "Reasons are set in Inventory settings."}
              </p>
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="adj-reference">
                Reference
              </label>
              <input
                id="adj-reference"
                className={page.input}
                value={reference}
                placeholder="Count sheet no, complaint no…"
                onChange={(e) => setReference(e.target.value)}
              />
            </div>
          </div>
        </section>

        <section className={page.card} aria-labelledby="adj-card-items">
          <div className={page.cardHeader}>
            <h2 id="adj-card-items" className={page.cardTitle}>
              Items
            </h2>
            <button
              type="button"
              className={page.btnSecondary}
              onClick={() => setLines((current) => [...current, blankLine()])}
            >
              + Add Item
            </button>
          </div>
          {stock.data && stock.data.items.length === 0 && (
            <p className={page.hint}>
              No item tracks stock yet. Tick Track inventory on an item (goods) first.
            </p>
          )}
          <div className={quote.tableWrapper}>
            <table className={quote.itemsTable}>
              <thead>
                <tr>
                  <th>Item</th>
                  <th style={{ width: "110px", textAlign: "right" }}>
                    {posted ? "Before this" : "On hand"}
                  </th>
                  <th style={{ width: "120px" }}>New quantity</th>
                  <th style={{ width: "120px" }}>Change (+/−)</th>
                  <th style={{ width: "120px", textAlign: "right" }}>Cost (₹)</th>
                  <th style={{ width: "130px", textAlign: "right" }}>Value</th>
                  <th style={{ width: "40px" }}></th>
                </tr>
              </thead>
              <tbody>
                {lines.map((line, index) => {
                  const row = byId.get(line.itemId);
                  const change = changeOf(line);
                  return (
                    <tr key={line.key}>
                      <td>
                        <SearchPicker
                          items={pickerItems}
                          value={line.typed ?? row?.name ?? ""}
                          selectedId={line.itemId || null}
                          onType={(text) =>
                            setLine(line.key, { typed: text, itemId: "", change: "", newQty: "" })
                          }
                          onPick={(picked) =>
                            setLine(line.key, {
                              itemId: picked.id,
                              typed: undefined,
                              change: "",
                              newQty: "",
                            })
                          }
                          meta={(p) =>
                            [p.code, `${whole(p.onHand)} ${p.unit} in stock`]
                              .filter(Boolean)
                              .join(" · ")
                          }
                          searchText={(p) => p.code}
                          noun={{ one: "item", many: "items" }}
                          inputId={`adj-item-${String(index)}`}
                          ariaLabel={`Item on line ${String(index + 1)}`}
                          emptyHint="Search a tracked item by name or code."
                        />
                      </td>
                      <td className={quote.lineTotal}>
                        {row ? `${whole(onHandOf(line.itemId))} ${row.unit}` : "—"}
                      </td>
                      <td>
                        <input
                          className={quote.input}
                          inputMode="numeric"
                          aria-label={`New quantity on line ${String(index + 1)}`}
                          value={newQtyOf(line)}
                          placeholder={row ? String(onHandOf(line.itemId)) : ""}
                          disabled={!line.itemId}
                          onChange={(e) => typeNewQty(line, e.target.value)}
                        />
                      </td>
                      <td>
                        <input
                          className={quote.input}
                          inputMode="numeric"
                          aria-label={`Change on line ${String(index + 1)}`}
                          placeholder="+5 or -2"
                          value={line.change}
                          disabled={!line.itemId}
                          onChange={(e) => typeChange(line, e.target.value)}
                        />
                      </td>
                      <td className={quote.lineTotal}>{row ? rupees(row.cost_price) : "—"}</td>
                      <td
                        className={`${quote.lineTotal} ${change !== null && change < 0 ? styles.out : ""}`}
                      >
                        {row && change !== null ? money(change * Number(row.cost_price)) : "—"}
                      </td>
                      <td>
                        <button
                          type="button"
                          className={quote.btnIconDanger}
                          aria-label={`Remove line ${String(index + 1)}`}
                          disabled={lines.length === 1}
                          onClick={() =>
                            setLines((current) => current.filter((l) => l.key !== line.key))
                          }
                        >
                          <Trash2Icon size={14} aria-hidden="true" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className={quote.totals}>
            <div className={quote.totalRow}>
              <span>Quantity change</span>
              <span>{signed(totalQty)}</span>
            </div>
            <div className={`${quote.totalRow} ${quote.grandTotal}`}>
              <span>Value change</span>
              <span>{money(totalValue)}</span>
            </div>
          </div>
        </section>

        <section className={page.card} aria-labelledby="adj-card-notes">
          <h2 id="adj-card-notes" className={page.cardTitle}>
            Notes
          </h2>
          <textarea
            id="adj-notes"
            aria-labelledby="adj-card-notes"
            className={page.textarea}
            rows={3}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
        </section>
      </form>

      <footer className={page.footer}>
        <button
          type="submit"
          form="adjustment-form"
          className={page.btnPrimary}
          disabled={save.isPending || isVoid}
        >
          {save.isPending ? "Saving…" : posted ? "Save changes" : "Post"}
        </button>
        {!posted && (
          <button
            type="button"
            className={page.btnSecondary}
            disabled={save.isPending || isVoid}
            onClick={() => submit(false)()}
          >
            Save as draft
          </button>
        )}
        <button
          type="button"
          className={page.btnSecondary}
          onClick={() => void navigate(back)}
          disabled={save.isPending}
        >
          Cancel
        </button>
      </footer>
    </div>
  );
}
