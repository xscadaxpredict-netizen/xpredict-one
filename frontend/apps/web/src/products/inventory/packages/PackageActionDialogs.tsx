import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import type { PackageRecord } from "../../dms/sales/api/types";
import { useVoidPackage } from "./usePackages";
import { apiErrorMessage } from "../../../shared/api/errorMessage";

function useModal(open: boolean) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);
  return ref;
}

export function VoidPackageDialog({
  pkg,
  onClose,
}: {
  pkg: PackageRecord | null;
  onClose: () => void;
}) {
  const ref = useModal(pkg !== null);
  const voidIt = useVoidPackage();
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    setReason("");
    setError("");
  }, [pkg?.id]);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!pkg) return;
    if (!reason.trim()) {
      setError("Say why it is voided: it is kept on the package.");
      return;
    }
    voidIt.mutate(
      { packageId: pkg.id, reason: reason.trim() },
      {
        onSuccess: onClose,
        onError: (err) => setError(apiErrorMessage(err, "The package was not voided.")),
      },
    );
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-labelledby="void-package-title">
      <div className={styles.header}>
        <div>
          <h2 id="void-package-title" className={styles.title}>
            Void {pkg?.package_no}
          </h2>
          <p className={styles.description}>
            The package slip stays on record with its number, marked Void. Its quantities become
            available to pack again on {pkg?.order_no}.
          </p>
        </div>
      </div>
      <form className={styles.form} onSubmit={submit} noValidate>
        <div className={styles.body}>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="void-package-reason">
              Reason<span className={styles.required}>*</span>
            </label>
            <textarea
              id="void-package-reason"
              className={styles.textarea}
              rows={3}
              value={reason}
              onChange={(e) => {
                setReason(e.target.value);
                setError("");
              }}
            />
          </div>
          {error && (
            <p className={styles.errorText} role="alert">
              {error}
            </p>
          )}
        </div>
        <div className={styles.footer}>
          <button type="button" className={styles.cancelButton} onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className={styles.dangerButton} disabled={voidIt.isPending}>
            {voidIt.isPending ? "Voiding..." : "Void package"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
