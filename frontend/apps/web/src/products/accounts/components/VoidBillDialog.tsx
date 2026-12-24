/**
 * VOID, the one decision on a bill once it is made (2026-12-15), as on an
 * invoice: kept on record with its number and a reason. An order's bill frees
 * its order, so it can be billed again. Refused once anything is paid.
 */

import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import type { Bill } from "../api/types";
import { useVoidBill } from "../hooks/useAccounts";
import { apiErrorMessage } from "../../../shared/api/errorMessage";

export function VoidBillDialog({ bill, onClose }: { bill: Bill | null; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const voidIt = useVoidBill();
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (bill && !dialog.open) dialog.showModal();
    if (!bill && dialog.open) dialog.close();
  }, [bill]);

  useEffect(() => {
    setReason("");
    setError("");
  }, [bill?.id]);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!bill) return;
    if (!reason.trim()) {
      setError("Say why it is voided: it is kept on the bill.");
      return;
    }
    voidIt.mutate(
      { billId: bill.id, reason: reason.trim() },
      {
        onSuccess: onClose,
        onError: (err) => setError(apiErrorMessage(err, "The bill was not voided.")),
      },
    );
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-labelledby="void-bill-title">
      <div className={styles.header}>
        <div>
          <h2 id="void-bill-title" className={styles.title}>
            Void {bill?.bill_no}
          </h2>
          <p className={styles.description}>
            The bill stays on record with its number, marked Void.
            {bill?.po_no
              ? ` Its purchase order ${bill.po_no} can then be billed again.`
              : ""}
          </p>
        </div>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="void-bill-reason">
              Reason<span className={styles.required}>*</span>
            </label>
            <textarea
              id="void-bill-reason"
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
            {voidIt.isPending ? "Voiding…" : "Void bill"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
