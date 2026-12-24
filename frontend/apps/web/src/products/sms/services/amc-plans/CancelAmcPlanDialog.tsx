/**
 * CANCEL AN AMC PLAN (the owner, 2026-12-04), a small white dialog: the reason
 * is required -- it is what people read later in its history. Its assets are
 * then free for another plan; a cancelled plan can be restored from its ⋮ while
 * no other plan covers them.
 */

import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import type { AmcPlan } from "./api/amcPlans";
import { useSetAmcPlanStatus } from "./hooks/useAmcPlans";

interface CancelAmcPlanDialogProps {
  /** The plan to cancel; null keeps the dialog closed. */
  target: AmcPlan | null;
  onClose: () => void;
}

export function CancelAmcPlanDialog({ target, onClose }: CancelAmcPlanDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const move = useSetAmcPlanStatus();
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
      setError("Say why the AMC plan is cancelled.");
      return;
    }
    setError("");
    move.mutate(
      { planId: target.id, status: "CANCELLED", reason: reason.trim() },
      {
        onSuccess: onClose,
        onError: (err) => setError(apiErrorMessage(err, "The AMC plan was not cancelled.")),
      },
    );
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-labelledby="cancel-amc-title">
      <div className={styles.header}>
        <h2 id="cancel-amc-title" className={styles.title}>
          Cancel {target?.amc_no}
        </h2>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          <p className={styles.description}>
            The plan stays on record as Cancelled, and its assets are no longer under AMC.
          </p>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="cancel-amc-reason">
              Reason <span aria-hidden="true">*</span>
            </label>
            <textarea
              id="cancel-amc-reason"
              className={styles.textarea}
              rows={3}
              required
              aria-invalid={error ? true : undefined}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. Customer did not renew"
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
            {move.isPending ? "Cancelling…" : "Cancel plan"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
