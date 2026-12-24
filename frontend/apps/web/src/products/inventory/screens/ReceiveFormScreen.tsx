/**
 * RECEIVE GOODS (Step 2, 2026-12-23), its own page: `inbound/receives/new?po=<id>`, from
 * To receive or a purchase order's own "Receive goods".
 *
 * Each line starts with everything still to come as accepted -- the usual case is that all
 * of it arrived. What was turned away moves to Rejected, with why. Only accepted goods
 * enter stock; the rest stays pending on the order.
 */

import { useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { formPageStyles as page } from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { apiErrorMessage } from "../../../shared/api/errorMessage";
import { AttachmentPicker, checkAttachments } from "../../../shared/components/Attachments";
import quote from "../../dms/sales/components/QuoteForm.module.css";
import type { ReceivableOrder } from "../api/movement";
import { today, whole } from "../components/stockWords";
import { useCreateReceive, useReceivableOrders } from "../hooks/useMovement";
import styles from "../components/Inventory.module.css";

interface Entry {
  accepted: string;
  rejected: string;
  reason: string;
}

const count = (value: string): number | null =>
  value.trim() === "" ? 0 : /^\d+$/.test(value.trim()) ? Number(value.trim()) : null;

export function ReceiveFormScreen() {
  const { membership } = useShellContext();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const listPath = `/${membership.org_slug}/inventory/inbound/receives`;
  const raw = params.get("back");
  // Back only to a page of this organisation, never where a crafted link points.
  const back = raw?.startsWith(`/${membership.org_slug}/`) && !raw.startsWith("//") ? raw : listPath;
  const { data, isPending, isError } = useReceivableOrders();
  const order = data?.find((po) => po.id === params.get("po"));

  if (!order) {
    return (
      <div className={page.page}>
        <header className={page.header}>
          <h1 className={page.title}>Receive goods</h1>
        </header>
        <p className={page.notice}>
          {isPending
            ? "Loading…"
            : isError
              ? "The purchase order could not be loaded."
              : "Nothing is left to receive on that purchase order."}
        </p>
        <p>
          <button type="button" className={page.btnSecondary} onClick={() => void navigate(back)}>
            Back
          </button>
        </p>
      </div>
    );
  }
  return (
    <ReceiveForm
      key={order.id}
      order={order}
      onClose={() => void navigate(back)}
      onSaved={(id) => void navigate(`${listPath}/${id}`)}
    />
  );
}

function ReceiveForm({
  order,
  onClose,
  onSaved,
}: {
  order: ReceivableOrder;
  onClose: () => void;
  onSaved: (id: string) => void;
}) {
  const save = useCreateReceive();
  const waiting = order.lines.filter((line) => line.pending > 0);
  const [entries, setEntries] = useState<Record<string, Entry>>(() =>
    Object.fromEntries(
      waiting.map((line) => [
        line.purchase_order_item_id,
        { accepted: String(line.pending), rejected: "", reason: "" },
      ]),
    ),
  );
  const [date, setDate] = useState(today());
  const [challan, setChallan] = useState("");
  const [notes, setNotes] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [error, setError] = useState<string | null>(null);

  const entry = (id: string): Entry =>
    entries[id] ?? { accepted: "", rejected: "", reason: "" };
  const change = (id: string, patch: Partial<Entry>) => {
    setError(null);
    setEntries((current) => ({ ...current, [id]: { ...entry(id), ...patch } }));
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const lines = [];
    for (const line of waiting) {
      const { accepted, rejected, reason } = entry(line.purchase_order_item_id);
      const taken = count(accepted);
      const refused = count(rejected);
      if (taken === null || refused === null) {
        setError(`${line.item_name}: quantities are whole numbers.`);
        return;
      }
      if (taken + refused > line.pending) {
        setError(
          `${line.item_name}: only ${whole(line.pending)} still to receive, ${whole(taken + refused)} entered.`,
        );
        return;
      }
      if (refused > 0 && !reason.trim()) {
        setError(`${line.item_name}: say why ${whole(refused)} were rejected.`);
        return;
      }
      if (taken + refused > 0)
        lines.push({
          purchase_order_item_id: line.purchase_order_item_id,
          accepted: taken,
          rejected: refused,
          reject_reason: reason.trim(),
        });
    }
    if (lines.length === 0) {
      setError("Enter how many you received.");
      return;
    }
    const badFile = checkAttachments(files);
    if (badFile) {
      setError(badFile);
      return;
    }
    save.mutate(
      {
        input: {
          purchase_order_id: order.id,
          receive_date: date,
          challan_no: challan,
          notes,
          lines,
        },
        files,
      },
      {
        onSuccess: (saved) => onSaved(saved.id),
        onError: (e) => setError(apiErrorMessage(e, "The goods were not received. Try again.")),
      },
    );
  };

  const intoStock = waiting.reduce(
    (sum, line) =>
      sum + (line.tracked ? (count(entry(line.purchase_order_item_id).accepted) ?? 0) : 0),
    0,
  );

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button type="button" className={page.back} onClick={onClose} aria-label="Back">
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>Receive goods</h1>
            <p className={page.subtitle}>
              {order.po_no} · {order.vendor_name}
            </p>
          </div>
        </div>
      </header>

      <form id="receive-form" className={page.body} onSubmit={submit} noValidate>
        {error && (
          <p className={page.banner} role="alert">
            {error}
          </p>
        )}

        <section className={page.card} aria-labelledby="receive-details">
          <h2 id="receive-details" className={page.cardTitle}>
            Receive
          </h2>
          <div className={page.pair}>
            <div className={page.field}>
              <label className={page.label} htmlFor="receive-date">
                Received on<span className={page.required}>*</span>
              </label>
              <input
                id="receive-date"
                type="date"
                className={page.input}
                max={today()}
                value={date}
                onChange={(e) => setDate(e.target.value || today())}
              />
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="receive-challan">
                Vendor challan number
              </label>
              <input
                id="receive-challan"
                className={page.input}
                maxLength={80}
                value={challan}
                placeholder="As printed on the delivery challan"
                onChange={(e) => setChallan(e.target.value)}
              />
            </div>
          </div>
        </section>

        <section className={page.card} aria-labelledby="receive-items">
          <h2 id="receive-items" className={page.cardTitle}>
            Items
          </h2>
          <div className={quote.tableWrapper}>
            <table className={quote.itemsTable}>
              <thead>
                <tr>
                  <th>Item</th>
                  <th style={{ width: "90px", textAlign: "right" }}>Ordered</th>
                  <th style={{ width: "110px", textAlign: "right" }}>Still to come</th>
                  <th style={{ width: "110px" }}>Accepted</th>
                  <th style={{ width: "110px" }}>Rejected</th>
                  <th style={{ width: "220px" }}>Why rejected</th>
                </tr>
              </thead>
              <tbody>
                {waiting.map((line) => {
                  const id = line.purchase_order_item_id;
                  const value = entry(id);
                  const refused = (count(value.rejected) ?? 0) > 0;
                  return (
                    <tr key={id}>
                      <td>
                        <strong>{line.item_name}</strong>
                        <div className={styles.muted}>
                          {[line.item_code, line.unit, line.tracked ? "" : "Stock not tracked"]
                            .filter(Boolean)
                            .join(" · ")}
                        </div>
                      </td>
                      <td className={quote.lineTotal}>{whole(line.ordered)}</td>
                      <td className={quote.lineTotal}>{whole(line.pending)}</td>
                      <td>
                        <input
                          className={quote.input}
                          inputMode="numeric"
                          aria-label={`Accepted, ${line.item_name}`}
                          value={value.accepted}
                          onChange={(e) => change(id, { accepted: e.target.value })}
                        />
                      </td>
                      <td>
                        <input
                          className={quote.input}
                          inputMode="numeric"
                          aria-label={`Rejected, ${line.item_name}`}
                          value={value.rejected}
                          placeholder="0"
                          onChange={(e) => {
                            // What is turned away is not taken in: keep the two within pending.
                            const refusedNow = count(e.target.value) ?? 0;
                            const taken = count(value.accepted) ?? 0;
                            const room = Math.max(line.pending - refusedNow, 0);
                            change(id, {
                              rejected: e.target.value,
                              ...(taken > room ? { accepted: String(room) } : {}),
                            });
                          }}
                        />
                      </td>
                      <td>
                        <input
                          className={quote.input}
                          aria-label={`Why rejected, ${line.item_name}`}
                          value={value.reason}
                          disabled={!refused}
                          maxLength={255}
                          placeholder={refused ? "Broken, wrong size…" : ""}
                          onChange={(e) => change(id, { reason: e.target.value })}
                        />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className={page.hint}>
            {whole(intoStock)} will be added to stock. Rejected goods are not; they stay pending on
            the purchase order until the replacement arrives.
          </p>
        </section>

        <section className={page.card} aria-labelledby="receive-notes-title">
          <h2 id="receive-notes-title" className={page.cardTitle}>
            Notes and files
          </h2>
          <textarea
            aria-labelledby="receive-notes-title"
            className={page.textarea}
            rows={3}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
          <AttachmentPicker
            id="receive-files"
            label="Vendor's challan or photos"
            files={files}
            onChange={setFiles}
            fieldClassName={page.field}
            labelClassName={page.label}
            inputClassName={page.input}
          />
        </section>
      </form>

      <footer className={page.footer}>
        <button
          type="submit"
          form="receive-form"
          className={page.btnPrimary}
          disabled={save.isPending}
        >
          {save.isPending ? "Saving…" : "Receive goods"}
        </button>
        <button
          type="button"
          className={page.btnSecondary}
          onClick={onClose}
          disabled={save.isPending}
        >
          Cancel
        </button>
      </footer>
    </div>
  );
}
