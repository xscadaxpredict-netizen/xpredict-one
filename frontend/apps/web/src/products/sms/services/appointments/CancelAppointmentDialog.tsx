/**
 * CANCEL AN APPOINTMENT (the owner, 2026-12-03), a small white dialog: the
 * reason is required -- it is what people read later in its history. Its
 * services become free to book on another appointment; a cancelled one can be
 * restored from its ⋮ while they still are.
 */

import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import type { Appointment } from "./api/appointments";
import { useSetAppointmentStatus } from "./hooks/useAppointments";

interface CancelAppointmentDialogProps {
  /** The appointment to cancel; null keeps the dialog closed. */
  target: Appointment | null;
  onClose: () => void;
}

export function CancelAppointmentDialog({ target, onClose }: CancelAppointmentDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const move = useSetAppointmentStatus();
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
      setError("Say why the appointment is cancelled.");
      return;
    }
    setError("");
    move.mutate(
      { appointmentId: target.id, status: "CANCELLED", reason: reason.trim() },
      {
        onSuccess: onClose,
        onError: (err) => setError(apiErrorMessage(err, "The appointment was not cancelled.")),
      },
    );
  };

  return (
    <dialog
      ref={ref}
      className={styles.dialog}
      onClose={onClose}
      aria-labelledby="cancel-sa-title"
    >
      <div className={styles.header}>
        <h2 id="cancel-sa-title" className={styles.title}>
          Cancel {target?.sa_no}
        </h2>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          <p className={styles.description}>
            The appointment stays on record as Cancelled, and its services can be booked on
            another one.
          </p>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="cancel-sa-reason">
              Reason <span aria-hidden="true">*</span>
            </label>
            <textarea
              id="cancel-sa-reason"
              className={styles.textarea}
              rows={3}
              required
              aria-invalid={error ? true : undefined}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. Customer away that day"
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
            {move.isPending ? "Cancelling…" : "Cancel appointment"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
