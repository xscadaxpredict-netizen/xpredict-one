/**
 * The two decisions on a sales order (2026-11-28), as small white dialogs:
 *
 * - CONFIRM: the order, its quote and its enquiry move together. A standard
 *   order makes its site; an AMC order covers one of the customer's sites (or
 *   makes a new one) for its period -- which may not overlap another AMC there.
 * - VOID: a confirmed order goes back, with a reason kept in its history. An
 *   AMC with scheduled visits says how many will be cancelled and asks again.
 */

import { useEffect, useRef, useState } from "react";
import { asProblem } from "@xpredict/api-client";
import { formDialogStyles as styles } from "@xpredict/ui";

import type { SalesOrder } from "../api/types";
import { useConfirmSalesOrder, useSiteChoices, useVoidSalesOrder } from "../hooks/useSalesOrders";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import { longDate } from "./salesWords";

/** Opens the native dialog while `open` is true. */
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

const NEW_SITE = "";

export function ConfirmOrderDialog({
  order,
  onClose,
}: {
  order: SalesOrder | null;
  onClose: () => void;
}) {
  const ref = useModal(order !== null);
  const amc = order?.type === "AMC";
  const { data: sites, isPending: sitesLoading } = useSiteChoices(order?.id, amc);
  const confirm = useConfirmSalesOrder();
  const [siteId, setSiteId] = useState(NEW_SITE);
  const [error, setError] = useState("");

  useEffect(() => {
    setError("");
    setSiteId(NEW_SITE);
  }, [order?.id]);
  // The customer's newest site is the usual one an AMC covers.
  useEffect(() => {
    if (sites && sites.length > 0) setSiteId(sites[0]?.id ?? NEW_SITE);
  }, [sites]);

  const missingPeriod = amc && (!order?.amc_start || !order?.amc_end);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!order || missingPeriod) return;
    setError("");
    confirm.mutate(
      { orderId: order.id, siteId: amc ? siteId || null : null },
      {
        onSuccess: onClose,
        onError: (err) => setError(apiErrorMessage(err, "The order could not be confirmed.")),
      },
    );
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-labelledby="confirm-order-title">
      <div className={styles.header}>
        <h2 id="confirm-order-title" className={styles.title}>
          Confirm {order?.order_no}
        </h2>
      </div>
      <form className={styles.form} onSubmit={submit}>
        <div className={styles.body}>
          <p className={styles.description}>
            {/* An order with no enquiry (2026-12-02) closes none and makes no site. */}
            {!order?.quote_no
              ? "The order is confirmed. It has no quote or enquiry to close."
              : !order.enquiry_no
              ? `The order is confirmed, and its quote ${order.quote_no} too.`
              : amc
                ? `The AMC is confirmed, its quote ${order.quote_no} too, and enquiry ${order.enquiry_no} is closed.`
                : `The order is confirmed, its quote ${order.quote_no} too, and enquiry ${order.enquiry_no} is closed. Its site is made for Site Services.`}
          </p>
          {amc && missingPeriod && (
            <p role="alert" className={styles.error}>Set the AMC&apos;s start and end dates (Edit) before confirming it.</p>
          )}
          {amc && !missingPeriod && (
            <>
              <p>
                Period: {longDate(order?.amc_start)} to {longDate(order?.amc_end)}
              </p>
              <div className={styles.field}>
                <label className={styles.label} htmlFor="confirm-order-site">
                  Site the AMC covers
                </label>
                <select
                  id="confirm-order-site"
                  className={styles.select}
                  value={siteId}
                  onChange={(e) => setSiteId(e.target.value)}
                  disabled={sitesLoading}
                >
                  {(sites ?? []).map((site) => (
                    <option key={site.id} value={site.id}>
                      {[site.oc_number, site.site_name || site.address].filter(Boolean).join(" · ")}
                    </option>
                  ))}
                  <option value={NEW_SITE}>A new site, at the order&apos;s shipping address</option>
                </select>
              </div>
            </>
          )}
          {error && <p role="alert" className={styles.error}>{error}</p>}
        </div>
        <div className={styles.footer}>
          <button type="button" className={styles.btnSecondary} onClick={onClose} disabled={confirm.isPending}>
            Cancel
          </button>
          <button type="submit" className={styles.btnPrimary} disabled={confirm.isPending || missingPeriod}>
            {confirm.isPending ? "Confirming…" : "Confirm"}
          </button>
        </div>
      </form>
    </dialog>
  );
}

export function VoidOrderDialog({
  order,
  onClose,
}: {
  order: SalesOrder | null;
  onClose: () => void;
}) {
  const ref = useModal(order !== null);
  const voidOrder = useVoidSalesOrder();
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  // Set once the server says what voiding would cancel; the next submit agrees.
  const [warning, setWarning] = useState("");

  useEffect(() => {
    setReason("");
    setError("");
    setWarning("");
  }, [order?.id]);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!order) return;
    setError("");
    voidOrder.mutate(
      { orderId: order.id, reason: reason.trim(), confirm: Boolean(warning) },
      {
        onSuccess: onClose,
        onError: (err) => {
          if (asProblem(err).code === "has_dependents") {
            setWarning(apiErrorMessage(err, "Voiding cancels scheduled visits."));
            return;
          }
          setError(apiErrorMessage(err, "The order could not be voided."));
        },
      },
    );
  };

  return (
    <dialog ref={ref} className={styles.dialog} onClose={onClose} aria-labelledby="void-order-title">
      <div className={styles.header}>
        <h2 id="void-order-title" className={styles.title}>
          Void {order?.order_no}
        </h2>
      </div>
      <form className={styles.form} onSubmit={submit}>
        <div className={styles.body}>
          <p className={styles.description}>
            The order stays on record as Void
            {order?.quote_no ? `; quote ${order.quote_no} goes back to Sent` : ""}
            {order?.enquiry_no ? ` and enquiry ${order.enquiry_no} to Quoted` : ""}.
          </p>
          <div className={styles.field}>
            <label className={styles.label} htmlFor="void-order-reason">
              Reason
            </label>
            <textarea
              id="void-order-reason"
              className={styles.textarea}
              rows={3}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Why is this order being voided?"
            />
          </div>
          {warning && <p role="alert" className={styles.error}>{warning} Void it anyway?</p>}
          {error && <p role="alert" className={styles.error}>{error}</p>}
        </div>
        <div className={styles.footer}>
          <button type="button" className={styles.btnSecondary} onClick={onClose} disabled={voidOrder.isPending}>
            Cancel
          </button>
          <button type="submit" className={styles.btnPrimary} disabled={voidOrder.isPending}>
            {voidOrder.isPending ? "Voiding…" : warning ? "Void and cancel visits" : "Void"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
