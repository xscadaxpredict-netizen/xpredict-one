/**
 * CANCEL A SCHEDULED MAINTENANCE (2026-12-07), a small white dialog: the reason
 * is required -- it is what people read later in its history. A cancelled
 * schedule makes no more visits; the work orders it already made stay. It can
 * be restored from its ⋮ while its plan is not cancelled.
 */

import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import type { MaintenanceSchedule } from "./api/maintenanceSchedules";
import { useSetMaintenanceScheduleStatus } from "./hooks/useMaintenanceSchedules";

interface CancelMaintenanceDialogProps {
  /** The schedule to cancel; null keeps the dialog closed. */
  target: MaintenanceSchedule | null;
  onClose: () => void;
}

export function CancelMaintenanceDialog({ target, onClose }: CancelMaintenanceDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const move = useSetMaintenanceScheduleStatus();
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
      setError("Say why the scheduled maintenance is cancelled.");
      return;
    }
    setError("");
    move.mutate(
      { scheduleId: target.id, status: "CANCELLED", reason: reason.trim() },
      {
        onSuccess: onClose,
        onError: (err) =>
          setError(apiErrorMessage(err, "The scheduled maintenance was not cancelled.")),
      },
    );
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-labelledby="cancel-sm-title">
      <div className={styles.header}>
        <h2 id="cancel-sm-title" className={styles.title}>
          Cancel {target?.sm_no}
        </h2>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          <p className={styles.description}>
            It makes no more visits. Work orders it has already made stay as they are.
          </p>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="cancel-sm-reason">
              Reason <span aria-hidden="true">*</span>
            </label>
            <textarea
              id="cancel-sm-reason"
              className={styles.textarea}
              rows={3}
              required
              aria-invalid={error ? true : undefined}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. Asset moved to another site"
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
            {move.isPending ? "Cancelling…" : "Cancel schedule"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
