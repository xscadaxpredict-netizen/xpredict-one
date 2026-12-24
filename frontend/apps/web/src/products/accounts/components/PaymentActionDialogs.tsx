import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import type { PaymentReceived } from "../../dms/sales/api/types";
import { useVoidPayment } from "../hooks/usePayments";
import { apiErrorMessage } from "../../../shared/api/errorMessage";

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

export function VoidPaymentDialog({
  payment,
  onClose,
}: {
  payment: PaymentReceived | null;
  onClose: () => void;
}) {
  const ref = useModal(payment !== null);
  const voidIt = useVoidPayment();
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    setReason("");
    setError("");
  }, [payment?.id]);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!payment) return;
    if (!reason.trim()) {
      setError("Say why it is voided: it is kept on the payment.");
      return;
    }
    voidIt.mutate(
      { paymentId: payment.id, reason: reason.trim() },
      {
        onSuccess: onClose,
        onError: (err) => setError(apiErrorMessage(err, "The payment was not voided.")),
      },
    );
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-labelledby="void-payment-title">
      <div className={styles.header}>
        <div>
          <h2 id="void-payment-title" className={styles.title}>
            Void {payment?.payment_no}
          </h2>
          <p className={styles.description}>
            The payment stays on record with its number, marked Void. Every invoice balance it
            settled will be restored.
          </p>
        </div>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="void-payment-reason">
              Reason<span className={styles.required}>*</span>
            </label>
            <textarea
              id="void-payment-reason"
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
            <p className={styles.errorText} role="alert">
              {error}
            </p>
          )}
        </div>
        <div className={styles.footer}>
          <button type="button" className={styles.cancelButton} onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className={styles.dangerButton} disabled={voidIt.isPending}>
            {voidIt.isPending ? "Voiding..." : "Void payment"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
