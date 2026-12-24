/**
 * REVISE A QUOTE (the owner, 2026-11-30), a small white dialog: a sent quote
 * is what the customer holds, so it is never edited -- Revise makes a new draft
 * version ("-R1", "-R2") to change and send, and keeps this one as Revised,
 * exactly as it was sent. The reason is required: it is what people read later.
 *
 * On success the new draft is handed to `onRevised`, which opens it in the
 * quote form.
 */

import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import type { Quotation, QuoteEnquiry } from "../api/types";
import { useReviseQuotation } from "../hooks/useEnquiries";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";

interface ReviseQuoteDialogProps {
  /** The quote to revise; null keeps the dialog closed. */
  /** `enquiry` null: a quote made with no enquiry (2026-12-02). */
  target: { quote: Quotation; enquiry: QuoteEnquiry | null } | null;
  onClose: () => void;
  onRevised: (revision: Quotation, enquiry: QuoteEnquiry | null) => void;
}

export function ReviseQuoteDialog({ target, onClose, onRevised }: ReviseQuoteDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const revise = useReviseQuotation();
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
  }, [target?.quote.id]);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!target) return;
    if (!reason.trim()) {
      setError("Say why the quote is being revised.");
      return;
    }
    setError("");
    revise.mutate(
      { enquiryId: target.enquiry?.id ?? null, quoteId: target.quote.id, reason: reason.trim() },
      {
        onSuccess: (revision) => onRevised(revision, target.enquiry),
        onError: (err) => setError(apiErrorMessage(err, "The quote could not be revised.")),
      },
    );
  };

  const quote = target?.quote;
  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-labelledby="revise-quote-title">
      <div className={styles.header}>
        <h2 id="revise-quote-title" className={styles.title}>
          Revise {quote?.quote_no}
        </h2>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          <p className={styles.description}>
            A new draft version is made from this quote for you to change and send.{" "}
            {quote?.quote_no} stays on record as Revised, exactly as the customer received it.
          </p>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="revise-quote-reason">
              Reason <span aria-hidden="true">*</span>
            </label>
            <textarea
              id="revise-quote-reason"
              className={styles.textarea}
              rows={3}
              required
              aria-invalid={error ? true : undefined}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. Customer asked for a lower price"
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
            disabled={revise.isPending}
          >
            Cancel
          </button>
          <button type="submit" className={styles.btnPrimary} disabled={revise.isPending}>
            {revise.isPending ? "Revising…" : "Revise"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
