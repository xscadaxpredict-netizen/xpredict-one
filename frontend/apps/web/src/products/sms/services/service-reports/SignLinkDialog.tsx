/**
 * THE SIGN LINK (2026-12-08), for a customer who was not there at the end of the
 * visit. The technician sends it however they already talk to the customer
 * (WhatsApp, SMS, email); the customer opens it WITHOUT signing in, sees the
 * report and signs -- which completes the visit.
 *
 * THE LINK IS THE PASSWORD: anybody it is forwarded to can sign. So it works
 * seven days, once, and "Make a new link" kills the old one. Nothing reaches
 * the clipboard until Copy is pressed (as invitation links, C56).
 */

import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import { formatDateTime } from "../../../../shared/format/date";
import type { ServiceReport } from "./api/serviceReports";
import { useMakeSignLink } from "./hooks/useServiceReports";

interface SignLinkDialogProps {
  /** Null keeps the dialog closed. */
  target: ServiceReport | null;
  onClose: () => void;
}

export function SignLinkDialog({ target, onClose }: SignLinkDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const make = useMakeSignLink();
  const [link, setLink] = useState<ServiceReport["sign_link"]>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (target && !dialog.open) dialog.showModal();
    if (!target && dialog.open) dialog.close();
  }, [target]);

  useEffect(() => {
    setLink(target?.sign_link ?? null);
    setCopied(false);
    setError("");
  }, [target?.id, target?.sign_link]);

  const makeOne = () => {
    if (!target) return;
    setError("");
    setCopied(false);
    make.mutate(target.id, {
      onSuccess: (report) => setLink(report.sign_link),
      onError: (err) => setError(apiErrorMessage(err, "The sign link was not made.")),
    });
  };

  const copy = () => {
    if (!link) return;
    void navigator.clipboard.writeText(link.url).then(
      () => setCopied(true),
      () => setError("The link could not be copied. Select it and copy it by hand."),
    );
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-labelledby="sign-link-title">
      <div className={styles.header}>
        <h2 id="sign-link-title" className={styles.title}>
          Sign link for {target?.sr_no}
        </h2>
      </div>
      <div className={styles.form}>
        <div className={styles.body}>
          <p className={styles.description}>
            Send this to the customer. They open it without signing in, read the report and
            sign, which completes the visit. Anybody holding the link can sign, so it works
            once and for seven days.
          </p>
          {link ? (
            <div className={styles.field}>
              <label className={styles.label} htmlFor="sign-link-url">
                Link
              </label>
              <input id="sign-link-url" className={styles.input} value={link.url} readOnly />
              <p className={styles.hint}>Works until {formatDateTime(link.expires_at)}.</p>
            </div>
          ) : (
            <p className={styles.hint}>No link yet. Make one to send it.</p>
          )}
          {copied && <p role="status" className={styles.hint}>Copied.</p>}
          {error && (
            <p role="alert" className={styles.error}>
              {error}
            </p>
          )}
        </div>
        <div className={styles.footer}>
          <button type="button" className={styles.btnSecondary} onClick={onClose}>
            Close
          </button>
          {link && (
            <button type="button" className={styles.btnSecondary} onClick={copy}>
              Copy link
            </button>
          )}
          <button type="button" className={styles.btnPrimary} onClick={makeOne} disabled={make.isPending}>
            {make.isPending ? "Making…" : link ? "Make a new link" : "Make a link"}
          </button>
        </div>
      </div>
    </dialog>
  );
}
