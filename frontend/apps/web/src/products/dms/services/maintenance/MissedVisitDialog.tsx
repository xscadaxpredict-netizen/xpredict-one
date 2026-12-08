/**
 * A MISSED VISIT'S TWO ACTIONS (the owner, 2026-12-08, Q122), a small white
 * dialog each, opened from the schedule's Visits tab:
 *
 *   Make it now   the visit's work order and an unassigned appointment, made
 *                 late for the day it will actually happen -- today or later,
 *                 today unless changed -- in the schedule's responsible
 *                 person's name. It still counts as the missed date's visit.
 *   Skip          the visit will not happen; WHY is required. Nothing is made
 *                 and the date is never missed again (Undo skip takes it back).
 *
 * The server checks it all again: the date really is missed, the day picked is
 * not in the past, the responsible person can still see the schedule.
 */

import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import { apiErrorMessage } from "../../shared/api/errorMessage";
import { formatDate } from "../../shared/format/date";
import type { MaintenanceSchedule } from "./api/maintenanceSchedules";
import { useMaintenanceVisitAction } from "./hooks/useMaintenanceSchedules";
import { timeWindow, todayIso } from "./maintenanceWords";

export interface MissedVisitTarget {
  schedule: MaintenanceSchedule;
  /** The missed visit's date (`YYYY-MM-DD`). */
  date: string;
  mode: "make" | "skip";
}

interface MissedVisitDialogProps {
  /** Null keeps the dialog closed. */
  target: MissedVisitTarget | null;
  onClose: () => void;
}

export function MissedVisitDialog({ target, onClose }: MissedVisitDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const act = useMaintenanceVisitAction();
  const [onDate, setOnDate] = useState(todayIso());
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (target && !dialog.open) dialog.showModal();
    if (!target && dialog.open) dialog.close();
  }, [target]);

  useEffect(() => {
    setOnDate(todayIso());
    setReason("");
    setError("");
  }, [target?.schedule.id, target?.date, target?.mode]);

  const making = target?.mode === "make";
  const visitWord = target ? formatDate(target.date) : "";

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!target) return;
    if (making && (!onDate || onDate < todayIso())) {
      setError("Pick when the visit will happen: today or later.");
      return;
    }
    if (!making && !reason.trim()) {
      setError("Say why the visit is skipped.");
      return;
    }
    setError("");
    act.mutate(
      making
        ? { scheduleId: target.schedule.id, date: target.date, action: "make", on_date: onDate }
        : {
            scheduleId: target.schedule.id,
            date: target.date,
            action: "skip",
            reason: reason.trim(),
          },
      {
        onSuccess: onClose,
        onError: (err) =>
          setError(
            apiErrorMessage(
              err,
              making ? "The visit was not made. Please try again." : "The visit was not skipped.",
            ),
          ),
      },
    );
  };

  const times = target ? timeWindow(target.schedule) : "";

  return (
    <dialog
      ref={ref}
      className={styles.dialog}
      onClose={onClose}
      aria-labelledby="missed-visit-title"
    >
      <div className={styles.header}>
        <h2 id="missed-visit-title" className={styles.title}>
          {making ? `Make the visit of ${visitWord} now` : `Skip the visit of ${visitWord}`}
        </h2>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          {making ? (
            <>
              <p className={styles.description}>
                Its work order and an unassigned appointment are made for the day it will
                happen, in {target?.schedule.responsible?.name ?? "the responsible person"}'s
                name. It still counts as the visit of {visitWord}.
              </p>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="missed-visit-on">
                  Visit on <span aria-hidden="true">*</span>
                </label>
                <input
                  id="missed-visit-on"
                  type="date"
                  className={styles.input}
                  value={onDate}
                  min={todayIso()}
                  aria-invalid={error ? true : undefined}
                  onChange={(e) => setOnDate(e.target.value)}
                />
                <p className={styles.hint}>
                  {times
                    ? `The appointment is at ${times}, as the template says.`
                    : "The template has no times, so only the work order is made."}
                </p>
              </div>
            </>
          ) : (
            <>
              <p className={styles.description}>
                Nothing is made, and the date is not shown as missed again. Undo skip takes it
                back.
              </p>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="missed-visit-reason">
                  Reason <span aria-hidden="true">*</span>
                </label>
                <textarea
                  id="missed-visit-reason"
                  className={styles.textarea}
                  rows={3}
                  aria-invalid={error ? true : undefined}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="e.g. Plant shut for the month"
                />
              </div>
            </>
          )}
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
            disabled={act.isPending}
          >
            Close
          </button>
          <button type="submit" className={styles.btnPrimary} disabled={act.isPending}>
            {act.isPending ? "Saving…" : making ? "Make it now" : "Skip visit"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
