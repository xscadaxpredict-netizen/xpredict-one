/**
 * VOID WITH A REASON -- the one decision on a payment made or an expense once
 * it is recorded (2026-12-15), as on a bill: kept on record with its number,
 * marked Void, the reason written on it.
 */

import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import { apiErrorMessage } from "../../../shared/api/errorMessage";

interface VoidReasonDialogProps {
  /** The record's number; null keeps the dialog closed. */
  recordNo: string | null;
  noun: string;
  description: string;
  pending: boolean;
  onVoid: (reason: string, callbacks: { onSuccess: () => void; onError: (e: unknown) => void }) => void;
  onClose: () => void;
}

export function VoidReasonDialog({
  recordNo,
  noun,
  description,
  pending,
  onVoid,
  onClose,
}: VoidReasonDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const id = `void-${noun.replace(/\s+/g, "-")}`;

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (recordNo && !dialog.open) dialog.showModal();
    if (!recordNo && dialog.open) dialog.close();
  }, [recordNo]);

  useEffect(() => {
    setReason("");
    setError("");
  }, [recordNo]);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!reason.trim()) {
      setError(`Say why it is voided: it is kept on the ${noun}.`);
      return;
    }
    onVoid(reason.trim(), {
      onSuccess: onClose,
      onError: (err) => setError(apiErrorMessage(err, `The ${noun} was not voided.`)),
    });
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-labelledby={`${id}-title`}>
      <div className={styles.header}>
        <div>
          <h2 id={`${id}-title`} className={styles.title}>
            Void {recordNo}
          </h2>
          <p className={styles.description}>{description}</p>
        </div>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          <div className={styles.field}>
            <label className={styles.label} htmlFor={`${id}-reason`}>
              Reason<span className={styles.required}>*</span>
            </label>
            <textarea
              id={`${id}-reason`}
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
          <button type="button" className={styles.btnSecondary} onClick={onClose} disabled={pending}>
            Cancel
          </button>
          <button type="submit" className={styles.btnPrimary} disabled={pending}>
            {pending ? "Voiding…" : `Void ${noun}`}
          </button>
        </div>
      </form>
    </dialog>
  );
}
