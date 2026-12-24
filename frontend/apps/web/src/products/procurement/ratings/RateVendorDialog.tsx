/**
 * RATE A VENDOR (the owner, 2026-12-19): four rows of 1-5 stars -- quality,
 * delivery, price, service -- and a comment. Opened from a bill ("Rate vendor")
 * or a vendor's Ratings tab; editing shows the stars already given.
 */

import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import { apiErrorMessage } from "../../../shared/api/errorMessage";
import { StarPicker } from "../../../shared/components/Stars";
import { SCORE_LABELS, type RatingScores, type VendorRating } from "./ratings";

interface RateVendorDialogProps {
  open: boolean;
  vendorName: string;
  /** What it is for, e.g. "Bill BL/SIM/2627/0003". */
  about?: string;
  existing?: VendorRating | null;
  pending: boolean;
  onSave: (scores: RatingScores, done: { onSuccess: () => void; onError: (e: unknown) => void }) => void;
  onClose: () => void;
}

const EMPTY: RatingScores = { quality: 0, delivery: 0, price: 0, service: 0, comment: "" };

export function RateVendorDialog({
  open,
  vendorName,
  about,
  existing,
  pending,
  onSave,
  onClose,
}: RateVendorDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const [scores, setScores] = useState<RatingScores>(EMPTY);
  const [error, setError] = useState("");

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
    if (open) {
      setError("");
      setScores(
        existing
          ? {
              quality: existing.quality,
              delivery: existing.delivery,
              price: existing.price,
              service: existing.service,
              comment: existing.comment,
            }
          : EMPTY,
      );
    }
  }, [open, existing]);

  const overall =
    SCORE_LABELS.every((s) => scores[s.key] > 0)
      ? (SCORE_LABELS.reduce((t, s) => t + scores[s.key], 0) / SCORE_LABELS.length).toFixed(2)
      : "";

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    const missing = SCORE_LABELS.find((s) => scores[s.key] < 1);
    if (missing) {
      setError(`Give ${missing.label.toLowerCase()} 1 to 5 stars.`);
      return;
    }
    onSave(
      { ...scores, comment: scores.comment.trim() },
      {
        onSuccess: onClose,
        onError: (err) => setError(apiErrorMessage(err, "The rating was not saved.")),
      },
    );
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-labelledby="rate-vendor-title">
      <div className={styles.header}>
        <div>
          <h2 id="rate-vendor-title" className={styles.title}>
            {existing ? "Edit rating" : "Rate vendor"} — {vendorName}
          </h2>
          {about && <p className={styles.description}>{about}</p>}
        </div>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          {SCORE_LABELS.map((s) => (
            <div
              key={s.key}
              className={styles.field}
              style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}
            >
              <div>
                <div className={styles.label}>{s.label}</div>
                <div className={styles.hint}>{s.hint}</div>
              </div>
              <StarPicker
                label={s.label}
                value={scores[s.key]}
                onChange={(n) => {
                  setError("");
                  setScores((prev) => ({ ...prev, [s.key]: n }));
                }}
              />
            </div>
          ))}
          {overall && (
            <p className={styles.hint} aria-live="polite">
              Overall: {overall} out of 5
            </p>
          )}
          <div className={styles.field}>
            <label className={styles.label} htmlFor="rate-comment">
              Comment
            </label>
            <textarea
              id="rate-comment"
              className={styles.textarea}
              rows={2}
              value={scores.comment}
              onChange={(e) => setScores((prev) => ({ ...prev, comment: e.target.value }))}
            />
          </div>
          {error && (
            <p className={styles.error} role="alert">
              {error}
            </p>
          )}
        </div>
        <div className={styles.footer}>
          <button type="button" className={styles.btnSecondary} onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className={styles.btnPrimary} disabled={pending}>
            {pending ? "Saving…" : "Save rating"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
