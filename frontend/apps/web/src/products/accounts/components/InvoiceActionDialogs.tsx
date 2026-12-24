/**
 * VOID, the one decision on an invoice once it is made (2026-11-30): an
 * invoice is never edited or deleted. Voiding keeps it on record with its
 * number (GST: never reused) and a reason; an order's invoice sends its order
 * back to Confirmed, so it can be invoiced again.
 */

import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import type { Invoice } from "../../dms/sales/api/types";
import { useVoidInvoice } from "../hooks/useInvoices";
import { apiErrorMessage } from "../../../shared/api/errorMessage";

/** Opens the native dialog while `open` is true. */
function useModal(open: boolean) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);
  return ref;
}

export function VoidInvoiceDialog({
  invoice,
  onClose,
}: {
  invoice: Invoice | null;
  onClose: () => void;
}) {
  const ref = useModal(invoice !== null);
  const voidIt = useVoidInvoice();
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    setReason("");
    setError("");
  }, [invoice?.id]);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!invoice) return;
    if (!reason.trim()) {
      setError("Say why it is voided: it is kept on the invoice.");
      return;
    }
    voidIt.mutate(
      { invoiceId: invoice.id, reason: reason.trim() },
      {
        onSuccess: onClose,
        onError: (err) => setError(apiErrorMessage(err, "The invoice was not voided.")),
      },
    );
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-labelledby="void-invoice-title">
      <div className={styles.header}>
        <div>
          <h2 id="void-invoice-title" className={styles.title}>
            Void {invoice?.invoice_no}
          </h2>
          <p className={styles.description}>
            The invoice stays on record with its number, marked Void.
            {invoice?.order_no
              ? ` Its sales order ${invoice.order_no} goes back to Confirmed, so a new invoice can be made.`
              : ""}
          </p>
        </div>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="void-invoice-reason">
              Reason<span className={styles.required}>*</span>
            </label>
            <textarea
              id="void-invoice-reason"
              className={styles.textarea}
              rows={3}
              value={reason}
              onChange={(e) => {
                setReason(e.target.value);
                setError("");
              }}
            />
          </div>
          {error && (
            <p className={styles.error} role="alert">
              {error}
            </p>
          )}
        </div>
        <div className={styles.footer}>
          <button type="button" className={styles.btnSecondary} onClick={onClose} disabled={voidIt.isPending}>
            Cancel
          </button>
          <button type="submit" className={styles.btnPrimary} disabled={voidIt.isPending}>
            {voidIt.isPending ? "Voiding…" : "Void invoice"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
