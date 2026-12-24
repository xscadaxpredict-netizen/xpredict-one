/**
 * APPLY TO INVOICE (2026-12-15): use what is left on a credit note to settle
 * another of THE SAME CUSTOMER'S unpaid invoices, instead of paying the money
 * back. The invoice moves Sent -> Partially paid -> Paid as with a payment.
 * (A return's credit note is applied to its own invoice automatically when the
 * goods are received, if that invoice still had something due.)
 */

import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import { apiErrorMessage } from "../../../shared/api/errorMessage";
import { longDate, rupees } from "../../dms/sales/components/salesWords";
import type { CreditNote, Invoice } from "../api/types";
import { useAccountsInvoices, useApplyCreditToInvoice } from "../hooks/useAccounts";

export function ApplyCreditDialog({
  creditNote,
  onClose,
}: {
  creditNote: CreditNote | null;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const { data: invoices } = useAccountsInvoices();
  const apply = useApplyCreditToInvoice();
  const [invoiceId, setInvoiceId] = useState("");
  const [amount, setAmount] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");

  // Only this customer's invoices with something still due.
  const choices: Invoice[] = (invoices ?? []).filter(
    (inv) =>
      (inv.status === "SENT" || inv.status === "PARTIALLY_PAID") &&
      Number(inv.balance_due) > 0 &&
      (!creditNote?.customer_id || inv.company_id === creditNote.customer_id),
  );
  const chosen = choices.find((inv) => inv.id === invoiceId);
  const available = Number(creditNote?.balance_remaining ?? 0);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (creditNote && !dialog.open) dialog.showModal();
    if (!creditNote && dialog.open) dialog.close();
  }, [creditNote]);

  useEffect(() => {
    setInvoiceId("");
    setAmount("");
    setNotes("");
    setError("");
  }, [creditNote?.id]);

  const pick = (id: string) => {
    setInvoiceId(id);
    setError("");
    const inv = choices.find((i) => i.id === id);
    if (inv) setAmount(Math.min(available, Number(inv.balance_due)).toFixed(2));
  };

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!creditNote) return;
    const value = Number(amount || 0);
    if (!chosen) {
      setError("Choose the invoice to apply the credit to.");
      return;
    }
    if (value <= 0 || value > available + 0.001 || value > Number(chosen.balance_due) + 0.001) {
      setError(
        `Enter an amount up to ${rupees(Math.min(available, Number(chosen.balance_due)))}.`,
      );
      return;
    }
    apply.mutate(
      {
        creditNoteId: creditNote.id,
        payload: { invoice_id: chosen.id, amount: value.toFixed(2), notes: notes.trim() },
      },
      {
        onSuccess: onClose,
        onError: (err) => setError(apiErrorMessage(err, "The credit was not applied.")),
      },
    );
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-labelledby="apply-credit-title">
      <div className={styles.header}>
        <div>
          <h2 id="apply-credit-title" className={styles.title}>
            Adjust {creditNote?.credit_note_no} against an invoice
          </h2>
          <p className={styles.description}>
            Use the credit to settle another of {creditNote?.buyer_name}'s unpaid invoices instead
            of paying it back. {rupees(available)} is available.
          </p>
        </div>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          {choices.length === 0 ? (
            <p className={styles.hint} role="status">
              {creditNote?.buyer_name} has no unpaid invoices. Record a refund instead, or keep the
              credit for their next invoice.
            </p>
          ) : (
            <>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="apply-credit-invoice">
                  Invoice<span className={styles.required}>*</span>
                </label>
                <select
                  id="apply-credit-invoice"
                  className={styles.select}
                  value={invoiceId}
                  onChange={(e) => pick(e.target.value)}
                >
                  <option value="">Select an unpaid invoice…</option>
                  {choices.map((inv) => (
                    <option key={inv.id} value={inv.id}>
                      {inv.invoice_no} · {longDate(inv.invoice_date)} · {rupees(inv.balance_due)} due
                    </option>
                  ))}
                </select>
              </div>
              <div className={styles.row}>
                <div className={styles.field}>
                  <label className={styles.label} htmlFor="apply-credit-amount">
                    Amount to apply (₹)<span className={styles.required}>*</span>
                  </label>
                  <input
                    id="apply-credit-amount"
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
                  {chosen && (
                    <p className={styles.hint}>
                      Up to {rupees(Math.min(available, Number(chosen.balance_due)))}
                    </p>
                  )}
                </div>
                <div className={styles.field}>
                  <label className={styles.label} htmlFor="apply-credit-notes">
                    Notes
                  </label>
                  <input
                    id="apply-credit-notes"
                    className={styles.input}
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                  />
                </div>
              </div>
            </>
          )}
          {error && (
            <p className={styles.error} role="alert">
              {error}
            </p>
          )}
        </div>
        <div className={styles.footer}>
          <button type="button" className={styles.btnSecondary} onClick={onClose} disabled={apply.isPending}>
            Cancel
          </button>
          <button
            type="submit"
            className={styles.btnPrimary}
            disabled={apply.isPending || choices.length === 0}
          >
            {apply.isPending ? "Adjusting…" : "Adjust credit"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
