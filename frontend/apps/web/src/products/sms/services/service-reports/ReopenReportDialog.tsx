/**
 * REOPEN A SIGNED SERVICE REPORT (2026-12-08), a small white dialog: WHY is
 * required. Both signatures are cleared -- they vouched for the report as it was
 * -- and its visit goes back to In Progress (a completed work order reopens too).
 */

import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import type { ServiceReport } from "./api/serviceReports";
import { useReopenServiceReport } from "./hooks/useServiceReports";

interface ReopenReportDialogProps {
  /** Null keeps the dialog closed. */
  target: ServiceReport | null;
  onClose: () => void;
}

export function ReopenReportDialog({ target, onClose }: ReopenReportDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const reopen = useReopenServiceReport();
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
      setError("Say why the service report is reopened.");
      return;
    }
    setError("");
    reopen.mutate(
      { reportId: target.id, reason: reason.trim() },
      {
        onSuccess: onClose,
        onError: (err) => setError(apiErrorMessage(err, "The service report was not reopened.")),
      },
    );
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-labelledby="reopen-sr-title">
      <div className={styles.header}>
        <h2 id="reopen-sr-title" className={styles.title}>
          Reopen {target?.sr_no}
        </h2>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          <p className={styles.description}>
            Both signatures are cleared and the visit goes back to In Progress until the report
            is signed again.
          </p>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="reopen-sr-reason">
              Reason <span aria-hidden="true">*</span>
            </label>
            <textarea
              id="reopen-sr-reason"
              className={styles.textarea}
              rows={3}
              aria-invalid={error ? true : undefined}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. Wrong part recorded"
            />
          </div>
          {error && (
            <p role="alert" className={styles.error}>
              {error}
            </p>
          )}
        </div>
        <div className={styles.footer}>
          <button type="button" className={styles.btnSecondary} onClick={onClose} disabled={reopen.isPending}>
            Keep it signed
          </button>
          <button type="submit" className={styles.btnPrimary} disabled={reopen.isPending}>
            {reopen.isPending ? "Reopening…" : "Reopen"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
