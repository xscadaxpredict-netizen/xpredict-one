/**
 * CANCEL A WORK ORDER (the owner, 2026-12-02), a small white dialog: the
 * reason is required -- it is what people read later in its history. A
 * cancelled work order can be restored from its ⋮; its request (if any) goes
 * back to New.
 */

import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import type { WorkOrder } from "./api/workOrders";
import { useSetWorkOrderStatus } from "./hooks/useWorkOrders";

interface CancelWorkOrderDialogProps {
  /** The work order to cancel; null keeps the dialog closed. */
  target: WorkOrder | null;
  onClose: () => void;
}

export function CancelWorkOrderDialog({ target, onClose }: CancelWorkOrderDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const move = useSetWorkOrderStatus();
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (target && !dialog.open) dialog.showModal();
    if (!target && dialog.open) dialog.close();
  }, [target]);

  useEffect(() => {
    setReason("");
    setError("");
  }, [target?.id]);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!target) return;
    if (!reason.trim()) {
      setError("Say why the work order is cancelled.");
      return;
    }
    setError("");
    move.mutate(
      { workOrderId: target.id, status: "CANCELLED", reason: reason.trim() },
      {
        onSuccess: onClose,
        onError: (err) => setError(apiErrorMessage(err, "The work order was not cancelled.")),
      },
    );
  };

  return (
    <dialog
      ref={ref}
      className={styles.dialog}
      onClose={onClose}
      aria-labelledby="cancel-wo-title"
    >
      <div className={styles.header}>
        <h2 id="cancel-wo-title" className={styles.title}>
          Cancel {target?.wo_no}
        </h2>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          <p className={styles.description}>
            The work order stays on record as Cancelled. You can restore it later from its menu.
          </p>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="cancel-wo-reason">
              Reason <span aria-hidden="true">*</span>
            </label>
            <textarea
              id="cancel-wo-reason"
              className={styles.textarea}
              rows={3}
              required
              aria-invalid={error ? true : undefined}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. Customer fixed it themselves"
            />
          </div>
          {error && (
            <p role="alert" className={styles.error}>
              {error}
            </p>
          )}
        </div>
        <div className={styles.footer}>
          <button
            type="button"
            className={styles.btnSecondary}
            onClick={onClose}
            disabled={move.isPending}
          >
            Keep it
          </button>
          <button type="submit" className={styles.btnPrimary} disabled={move.isPending}>
            {move.isPending ? "Cancelling…" : "Cancel work order"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
