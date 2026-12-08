/**
 * SIGN A SERVICE REPORT ON THE DEVICE (2026-12-08), a small white dialog:
 *
 *   technician   signs first -- they vouch for the report as it stands. Any
 *                change afterwards clears this signature (the server's rule).
 *   customer     the person signing for the customer gives their name and
 *                signs. THIS LOCKS THE REPORT AND COMPLETES THE VISIT.
 *
 * The pad hands over a PNG; the server checks it is one.
 */

import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import { apiErrorMessage } from "../../shared/api/errorMessage";
import { SignaturePad } from "../../site-services/components/SignaturePad";
import type { ServiceReport } from "./api/serviceReports";
import { useSignServiceReport } from "./hooks/useServiceReports";

export interface SignTarget {
  report: ServiceReport;
  signer: "technician" | "customer";
}

interface SignReportDialogProps {
  /** Null keeps the dialog closed. */
  target: SignTarget | null;
  onClose: () => void;
}

export function SignReportDialog({ target, onClose }: SignReportDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const sign = useSignServiceReport();
  const [signature, setSignature] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (target && !dialog.open) dialog.showModal();
    if (!target && dialog.open) dialog.close();
  }, [target]);

  useEffect(() => {
    setSignature("");
    setName("");
    setError("");
  }, [target?.report.id, target?.signer]);

  const customer = target?.signer === "customer";

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!target) return;
    if (customer && !name.trim()) {
      setError("Give the name of the person signing for the customer.");
      return;
    }
    if (!signature) {
      setError("Sign in the box first.");
      return;
    }
    setError("");
    sign.mutate(
      {
        reportId: target.report.id,
        signer: target.signer,
        signature,
        ...(customer ? { customer_name: name.trim() } : {}),
      },
      {
        onSuccess: onClose,
        onError: (err) => setError(apiErrorMessage(err, "The report was not signed.")),
      },
    );
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-labelledby="sign-sr-title">
      <div className={styles.header}>
        <h2 id="sign-sr-title" className={styles.title}>
          {customer ? `Customer signs ${target?.report.sr_no ?? ""}` : `Technician signs ${target?.report.sr_no ?? ""}`}
        </h2>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          <p className={styles.description}>
            {customer
              ? "Signing locks the report and completes the visit. Hand the device to the customer."
              : "You vouch for the report as it stands. Changing it afterwards clears this signature."}
          </p>
          {customer && (
            <div className={styles.field}>
              <label className={styles.label} htmlFor="sign-sr-name">
                Name of the person signing <span aria-hidden="true">*</span>
              </label>
              <input
                id="sign-sr-name"
                className={styles.input}
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Priya Sharma"
              />
            </div>
          )}
          <SignaturePad
            label={customer ? "Customer's signature" : "Technician's signature"}
            value={signature}
            onChange={(value: string) => setSignature(value ?? "")}
          />
          {error && (
            <p role="alert" className={styles.error}>
              {error}
            </p>
          )}
        </div>
        <div className={styles.footer}>
          <button type="button" className={styles.btnSecondary} onClick={onClose} disabled={sign.isPending}>
            Close
          </button>
          <button type="submit" className={styles.btnPrimary} disabled={sign.isPending}>
            {sign.isPending ? "Signing…" : "Sign"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
