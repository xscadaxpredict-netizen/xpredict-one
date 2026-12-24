/**
 * RECORD PAYMENTS (the owner, 2026-12-19) -- the Payment Planner's last step.
 * The person has ticked the bills and typed what to pay against each; this asks
 * once for how the money went out (date, mode, bank, reference) and shows, per
 * vendor, the bills and the total. Confirm makes ONE payment per vendor, in one
 * request: if any is refused, none is saved.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import { apiErrorMessage } from "../../../shared/api/errorMessage";
import type { PaymentMode } from "../../dms/sales/api/types";
import { PAYMENT_MODE_LABEL, rupees } from "../../dms/sales/components/salesWords";
import type { PaidThrough, PaymentMade, PlannerBill } from "../api/types";
import { usePayingBanks, useRecordPaymentsBatch } from "../hooks/useAccounts";
import { PAID_THROUGH_LABEL, today } from "./payablesWords";

export interface ChosenPayment {
  bill: PlannerBill;
  amount: number;
}

interface RecordPaymentsDialogProps {
  /** The bills chosen and the amount against each; empty keeps the dialog closed. */
  chosen: ChosenPayment[];
  open: boolean;
  onClose: () => void;
  onDone: (payments: PaymentMade[]) => void;
}

/** The chosen bills, grouped by vendor in the order they were ticked. */
function byVendor(chosen: ChosenPayment[]) {
  const groups = new Map<string, { name: string; rows: ChosenPayment[]; total: number }>();
  for (const row of chosen) {
    const key = row.bill.vendor_id ?? `name:${row.bill.vendor_name}`;
    const group = groups.get(key) ?? { name: row.bill.vendor_name, rows: [], total: 0 };
    group.rows.push(row);
    group.total += row.amount;
    groups.set(key, group);
  }
  return [...groups.values()];
}

export function RecordPaymentsDialog({ chosen, open, onClose, onDone }: RecordPaymentsDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const record = useRecordPaymentsBatch();
  // One account pays them all: the bills' own territory's only when they share one.
  const places = new Set(chosen.map((c) => c.bill.territory_id));
  const { data: banks } = usePayingBanks(places.size === 1 ? [...places][0] : null);
  const [paymentDate, setPaymentDate] = useState(today());
  const [mode, setMode] = useState<PaymentMode>("BANK_TRANSFER");
  const [paidThrough, setPaidThrough] = useState<PaidThrough>("BANK");
  const [bankAccountId, setBankAccountId] = useState("");
  const [referenceNo, setReferenceNo] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");

  const groups = useMemo(() => byVendor(chosen), [chosen]);
  const grand = groups.reduce((sum, g) => sum + g.total, 0);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
    if (open) setError("");
  }, [open]);

  // The default active bank account, once banks load.
  useEffect(() => {
    if (!banks || banks.some((b) => b.id === bankAccountId)) return;
    const def = banks.find((b) => b.is_default && b.is_active) ?? banks.find((b) => b.is_active);
    setBankAccountId(def?.id ?? "");
  }, [banks, bankAccountId]);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (paidThrough === "BANK" && !bankAccountId) {
      setError("Select the bank account the money was paid from.");
      return;
    }
    record.mutate(
      {
        payment_date: paymentDate,
        mode,
        reference_no: referenceNo.trim(),
        paid_through: paidThrough,
        bank_account_id: paidThrough === "BANK" ? bankAccountId : null,
        notes: notes.trim(),
        allocations: chosen.map((c) => ({ bill_id: c.bill.bill_id, amount: c.amount.toFixed(2) })),
      },
      {
        onSuccess: (payments) => onDone(payments),
        onError: (err) => setError(apiErrorMessage(err, "The payments were not recorded.")),
      },
    );
  };

  return (
    <dialog ref={ref} className={`${styles.dialog} ${styles.wide}`} onClose={onClose} aria-labelledby="record-payments-title">
      <div className={styles.header}>
        <div>
          <h2 id="record-payments-title" className={styles.title}>
            Record payments
          </h2>
          <p className={styles.description}>
            {groups.length === 1
              ? "One payment will be recorded."
              : `${String(groups.length)} payments will be recorded — one for each vendor.`}{" "}
            Each bill turns Paid or Partially paid.
          </p>
        </div>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "var(--text-sm)" }}>
            
            <tbody>
              {groups.map((group) => (
                <tr key={group.name} style={{ borderBottom: "1px solid var(--color-border)" }}>
                  <th scope="row" style={{ textAlign: "left", padding: "var(--space-2) 0", fontWeight: 500 }}>
                    {group.name}
                    <div style={{ fontWeight: 400, color: "var(--color-text-3)", fontSize: "var(--text-xs)" }}>
                      {group.rows.map((r) => r.bill.bill_no).join(", ")}
                    </div>
                  </th>
                  <td style={{ textAlign: "right", padding: "var(--space-2) 0", whiteSpace: "nowrap" }}>
                    {rupees(group.total)}
                  </td>
                </tr>
              ))}
              <tr>
                <th scope="row" style={{ textAlign: "left", padding: "var(--space-2) 0" }}>
                  Total
                </th>
                <td style={{ textAlign: "right", padding: "var(--space-2) 0", fontWeight: 600 }}>
                  {rupees(grand)}
                </td>
              </tr>
            </tbody>
          </table>

          <div className={styles.field}>
            <label className={styles.label} htmlFor="rp-date">
              Payment date<span className={styles.required}>*</span>
            </label>
            <input
              id="rp-date"
              type="date"
              className={styles.input}
              value={paymentDate}
              onChange={(e) => setPaymentDate(e.target.value || today())}
            />
          </div>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="rp-mode">
              Payment mode
            </label>
            <select
              id="rp-mode"
              className={styles.select}
              value={mode}
              onChange={(e) => setMode(e.target.value as PaymentMode)}
            >
              {(Object.keys(PAYMENT_MODE_LABEL) as PaymentMode[]).map((m) => (
                <option key={m} value={m}>
                  {PAYMENT_MODE_LABEL[m]}
                </option>
              ))}
            </select>
          </div>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="rp-through">
              Paid through
            </label>
            <select
              id="rp-through"
              className={styles.select}
              value={paidThrough}
              onChange={(e) => setPaidThrough(e.target.value as PaidThrough)}
            >
              {(Object.keys(PAID_THROUGH_LABEL) as PaidThrough[]).map((k) => (
                <option key={k} value={k}>
                  {PAID_THROUGH_LABEL[k]}
                </option>
              ))}
            </select>
          </div>
          {paidThrough === "BANK" && (
            <div className={styles.field}>
              <label className={styles.label} htmlFor="rp-bank">
                Bank account<span className={styles.required}>*</span>
              </label>
              <select
                id="rp-bank"
                className={styles.select}
                value={bankAccountId}
                onChange={(e) => setBankAccountId(e.target.value)}
              >
                <option value="">Select bank account...</option>
                {(banks ?? [])
                  .filter((b) => b.is_active)
                  .map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.bank_name} — {b.account_no}
                    </option>
                  ))}
              </select>
            </div>
          )}
          <div className={styles.field}>
            <label className={styles.label} htmlFor="rp-ref">
              Reference / UTR
            </label>
            <input
              id="rp-ref"
              className={styles.input}
              maxLength={100}
              value={referenceNo}
              onChange={(e) => setReferenceNo(e.target.value)}
            />
          </div>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="rp-notes">
              Notes
            </label>
            <textarea
              id="rp-notes"
              className={styles.textarea}
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          </div>
          {error && (
            <p className={styles.error} role="alert">
              {error}
            </p>
          )}
        </div>
        <div className={styles.footer}>
          <button type="button" className={styles.btnSecondary} onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className={styles.btnPrimary} disabled={record.isPending}>
            {record.isPending ? "Recording…" : `Record ${rupees(grand)}`}
          </button>
        </div>
      </form>
    </dialog>
  );
}
