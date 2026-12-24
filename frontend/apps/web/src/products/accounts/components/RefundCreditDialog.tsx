/**
 * RECORD REFUND (2026-12-15): the credit is paid back to the customer -- the
 * usual end of a return on an invoice that was already paid. Paid from a bank
 * account or cash, with the mode and a UTR / cheque number, as a payment is.
 */

import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import { apiErrorMessage } from "../../../shared/api/errorMessage";
import type { PaymentMode } from "../../dms/sales/api/types";
import { PAYMENT_MODE_LABEL, rupees } from "../../dms/sales/components/salesWords";
import type { CreditNote, PaidThrough } from "../api/types";
import { usePayingBanks, useRefundCreditNote } from "../hooks/useAccounts";
import { PAID_THROUGH_LABEL } from "./payablesWords";

export function RefundCreditDialog({
  creditNote,
  onClose,
}: {
  creditNote: CreditNote | null;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const { data: banks } = usePayingBanks(creditNote?.territory_id);
  const refund = useRefundCreditNote();
  const [amount, setAmount] = useState("");
  const [paidThrough, setPaidThrough] = useState<PaidThrough>("BANK");
  const [bankId, setBankId] = useState("");
  const [mode, setMode] = useState<PaymentMode>("BANK_TRANSFER");
  const [reference, setReference] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");
  const available = Number(creditNote?.balance_remaining ?? 0);
  const activeBanks = (banks ?? []).filter((b) => b.is_active !== false);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (creditNote && !dialog.open) dialog.showModal();
    if (!creditNote && dialog.open) dialog.close();
  }, [creditNote]);

  useEffect(() => {
    setAmount(creditNote ? Number(creditNote.balance_remaining).toFixed(2) : "");
    setPaidThrough("BANK");
    setMode("BANK_TRANSFER");
    setReference("");
    setNotes("");
    setError("");
  }, [creditNote?.id, creditNote]);

  useEffect(() => {
    if (activeBanks.length > 0 && !activeBanks.some((b) => b.id === bankId)) {
      setBankId((activeBanks.find((b) => b.is_default) ?? activeBanks[0])!.id);
    }
  }, [activeBanks, bankId]);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!creditNote) return;
    const value = Number(amount || 0);
    if (value <= 0 || value > available + 0.001) {
      setError(`Enter an amount up to ${rupees(available)}.`);
      return;
    }
    if (paidThrough === "BANK" && !bankId) {
      setError("Select the bank account the refund was paid from.");
      return;
    }
    refund.mutate(
      {
        creditNoteId: creditNote.id,
        payload: {
          amount: value.toFixed(2),
          bank_account_id: paidThrough === "BANK" ? bankId : null,
          payment_mode: paidThrough === "CASH" ? "CASH" : mode,
          reference_no: reference.trim(),
          notes: notes.trim(),
        },
      },
      {
        onSuccess: onClose,
        onError: (err) => setError(apiErrorMessage(err, "The refund was not recorded.")),
      },
    );
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-labelledby="refund-credit-title">
      <div className={styles.header}>
        <div>
          <h2 id="refund-credit-title" className={styles.title}>
            Refund {creditNote?.credit_note_no}
          </h2>
          <p className={styles.description}>
            Pay the credit back to {creditNote?.buyer_name}. {rupees(available)} is available.
          </p>
        </div>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          <div className={styles.row}>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="refund-amount">
                Refund amount (₹)<span className={styles.required}>*</span>
              </label>
              <input
                id="refund-amount"
                type="number"
                step="0.01"
                min="0"
                className={styles.input}
                value={amount}
                onChange={(e) => {
                  setAmount(e.target.value);
                  setError("");
                }}
              />
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="refund-paid-from">
                Paid from
              </label>
              <select
                id="refund-paid-from"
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
          </div>

          {paidThrough === "BANK" && (
            <div className={styles.row}>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="refund-bank">
                  Bank account<span className={styles.required}>*</span>
                </label>
                <select
                  id="refund-bank"
                  className={styles.select}
                  value={bankId}
                  onChange={(e) => setBankId(e.target.value)}
                >
                  <option value="">Select bank account…</option>
                  {activeBanks.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.bank_name} — {b.account_no}
                    </option>
                  ))}
                </select>
              </div>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="refund-mode">
                  Payment mode
                </label>
                <select
                  id="refund-mode"
                  className={styles.select}
                  value={mode}
                  onChange={(e) => setMode(e.target.value as PaymentMode)}
                >
                  {(Object.keys(PAYMENT_MODE_LABEL) as PaymentMode[])
                    .filter((m) => m !== "CASH")
                    .map((m) => (
                      <option key={m} value={m}>
                        {PAYMENT_MODE_LABEL[m]}
                      </option>
                    ))}
                </select>
              </div>
            </div>
          )}

          <div className={styles.row}>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="refund-reference">
                Reference # (UTR / Cheque No.)
              </label>
              <input
                id="refund-reference"
                className={styles.input}
                value={reference}
                onChange={(e) => setReference(e.target.value)}
              />
            </div>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="refund-notes">
                Notes
              </label>
              <input
                id="refund-notes"
                className={styles.input}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
            </div>
          </div>
          {error && (
            <p className={styles.error} role="alert">
              {error}
            </p>
          )}
        </div>
        <div className={styles.footer}>
          <button type="button" className={styles.btnSecondary} onClick={onClose} disabled={refund.isPending}>
            Cancel
          </button>
          <button type="submit" className={styles.btnPrimary} disabled={refund.isPending}>
            {refund.isPending ? "Saving…" : "Record refund"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
