import { useEffect, useRef, useState } from "react";
import { formDialogStyles as styles } from "@xpredict/ui";

import type { PurchaseOrder } from "../api/types";
import { useCancelPurchaseOrder, useSendPurchaseOrder } from "../hooks/usePurchase";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";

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

export function SendPODialog({
  order,
  onClose,
}: {
  order: PurchaseOrder | null;
  onClose: () => void;
}) {
  const ref = useModal(order !== null);
  const sendPO = useSendPurchaseOrder();
  const [error, setError] = useState("");

  useEffect(() => {
    setError("");
  }, [order?.id]);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!order) return;
    sendPO.mutate(order.id, {
      onSuccess: () => onClose(),
      onError: (err) => setError(apiErrorMessage(err, "Could not mark purchase order as sent.")),
    });
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-label="Mark PO as sent">
      <form onSubmit={submit} className={styles.form}>
        <h2 className={styles.title}>Mark {order?.po_no} as Sent?</h2>
        <p className={styles.description}>
          Once marked as Sent, line items and rates are locked so the PO matches what was issued to{" "}
          <strong>{order?.vendor_name}</strong>.
        </p>
        {error && <p className={styles.error}>{error}</p>}
        <div className={styles.actions}>
          <button type="button" className={styles.cancel} onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className={styles.submit} disabled={sendPO.isPending}>
            {sendPO.isPending ? "Sending..." : "Mark as Sent"}
          </button>
        </div>
      </form>
    </dialog>
  );
}

export function CancelPODialog({
  order,
  onClose,
}: {
  order: PurchaseOrder | null;
  onClose: () => void;
}) {
  const ref = useModal(order !== null);
  const cancelPO = useCancelPurchaseOrder();
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    setReason("");
    setError("");
  }, [order?.id]);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!order) return;
    cancelPO.mutate(
      { id: order.id, reason: reason.trim() },
      {
        onSuccess: () => onClose(),
        onError: (err) => setError(apiErrorMessage(err, "Could not cancel purchase order.")),
      },
    );
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-label="Cancel Purchase Order">
      <form onSubmit={submit} className={styles.form}>
        <h2 className={styles.title}>Cancel {order?.po_no}</h2>
        <p className={styles.description}>
          Cancel this purchase order for <strong>{order?.vendor_name}</strong>? It stays in
          history as Cancelled.
        </p>
        <label className={styles.field}>
          <span>Reason (optional)</span>
          <textarea
            rows={3}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="e.g., Vendor out of stock, revised quote"
          />
        </label>
        {error && <p className={styles.error}>{error}</p>}
        <div className={styles.actions}>
          <button type="button" className={styles.cancel} onClick={onClose}>
            Keep PO
          </button>
          <button type="submit" className={styles.danger} disabled={cancelPO.isPending}>
            {cancelPO.isPending ? "Cancelling..." : "Cancel PO"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
