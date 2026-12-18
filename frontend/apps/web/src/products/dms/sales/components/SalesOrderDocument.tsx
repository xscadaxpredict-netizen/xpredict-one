/**
 * THE SALES ORDER AS A DOCUMENT (the owner, 2026-11-28: "a formal document like
 * Zoho's sales order"): who it is from and to, the order's number, dates and
 * references, its lines with tax, totals, terms and a signature line. Print
 * (the browser's, which also saves as PDF) prints the paper alone.
 */

import { useEffect, useRef } from "react";

import type { SalesOrder } from "../api/types";
import { ORDER_STATUS_LABEL, QUOTE_TYPE_LABEL, longDate, money } from "./salesWords";
import styles from "./SalesOrderDocument.module.css";

interface SalesOrderDocumentProps {
  order: SalesOrder | null;
  onClose: () => void;
}

export function SalesOrderDocument({ order, onClose }: SalesOrderDocumentProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (order && !dialog.open) dialog.showModal();
    if (!order && dialog.open) dialog.close();
  }, [order]);

  const taxable = order?.items.reduce((sum, i) => sum + Number(i.taxable_amount), 0) ?? 0;
  const gst = order?.items.reduce((sum, i) => sum + Number(i.gst_amount), 0) ?? 0;
  const total = order?.items.reduce((sum, i) => sum + Number(i.total_amount), 0) ?? 0;

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      onClose={onClose}
      aria-label={order ? `Sales order ${order.order_no}` : "Sales order"}
      data-print-document={order ? "" : undefined}
    >
      <div className={styles.toolbar} data-print-hide>
        <button type="button" className={styles.primary} onClick={() => window.print()}>
          Print / Save as PDF
        </button>
        <button type="button" className={styles.button} onClick={onClose}>
          Close
        </button>
      </div>

      {order && (
        <article className={styles.paper}>
          <header className={styles.top}>
            <div className={styles.from}>
              {/* The seller as its quote printed it. */}
              <strong>{order.from_details.company_name}</strong>
              <div style={{ whiteSpace: "pre-line" }}>{order.from_details.address}</div>
              <div>{order.from_details.state}</div>
              <div>
                {[order.from_details.phone, order.from_details.email].filter(Boolean).join(" · ")}
              </div>
              {order.from_details.gst && <div>GSTIN {order.from_details.gst}</div>}
            </div>
            <div>
              <h1 className={styles.docTitle}>
                {order.type === "AMC" ? "AMC SALES ORDER" : "SALES ORDER"}
              </h1>
              <p className={styles.number}># {order.order_no}</p>
              <div style={{ textAlign: "right" }}>
                <span className={styles.stamp} data-status={order.status}>
                  {ORDER_STATUS_LABEL[order.status]}
                </span>
              </div>
            </div>
          </header>

          <section className={styles.parties}>
            <div>
              <p className={styles.label}>Bill to</p>
              <strong>{order.customer_name}</strong>
              <div style={{ whiteSpace: "pre-line" }}>{order.billing_address}</div>
              <div>{[order.contact_person, order.phone].filter(Boolean).join(" · ")}</div>
              {order.gst && <div>GSTIN {order.gst}</div>}
            </div>
            <div>
              <p className={styles.label}>Ship to</p>
              <div style={{ whiteSpace: "pre-line" }}>
                {order.shipping_address || order.billing_address}
              </div>
              <div>{order.shipping_pincode}</div>
            </div>
            <dl className={styles.meta}>
              <dt>Order date</dt>
              <dd>{longDate(order.order_date)}</dd>
              {order.type === "AMC" && (
                <>
                  <dt>Service from</dt>
                  <dd>{longDate(order.expected_date)}</dd>
                </>
              )}
              <dt>{order.quote_no ? "Quote" : "Reference"}</dt>
              <dd>{order.quote_no ?? (order.reference_no || "—")}</dd>
              {order.enquiry_no && (
                <>
                  <dt>Enquiry</dt>
                  <dd>{order.enquiry_no}</dd>
                </>
              )}
              <dt>Type</dt>
              <dd>{QUOTE_TYPE_LABEL[order.type]}</dd>
              {order.type === "AMC" && (
                <>
                  <dt>AMC period</dt>
                  <dd>
                    {order.amc_start
                      ? `${longDate(order.amc_start)} – ${longDate(order.amc_end)}`
                      : "—"}
                  </dd>
                  <dt>Interval</dt>
                  <dd>{order.service_interval || "—"}</dd>
                </>
              )}
            </dl>
          </section>

          <table className={styles.lines}>
            <thead>
              <tr>
                <th scope="col">#</th>
                <th scope="col">Item &amp; description</th>
                <th scope="col">HSN/SAC</th>
                <th scope="col" className={styles.num}>
                  Qty
                </th>
                <th scope="col" className={styles.num}>
                  Rate
                </th>
                <th scope="col" className={styles.num}>
                  GST
                </th>
                <th scope="col" className={styles.num}>
                  Amount
                </th>
              </tr>
            </thead>
            <tbody>
              {order.items.map((item, index) => (
                <tr key={item.id}>
                  <td>{index + 1}</td>
                  <td>
                    {/* The item's name, then its description (optional, 2026-12-02). */}
                    {item.item_name ? <strong>{item.item_name}</strong> : item.description}
                    {item.item_name && item.description && <div>{item.description}</div>}
                  </td>
                  <td>{item.hsn || "—"}</td>
                  <td className={styles.num}>
                    {item.quantity} {item.unit}
                  </td>
                  <td className={styles.num}>
                    {money(Number(item.taxable_amount) / Math.max(1, item.quantity))}
                  </td>
                  <td className={styles.num}>{item.gst_rate}%</td>
                  <td className={styles.num}>{money(item.total_amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <dl className={styles.totals}>
            <dt>Sub total</dt>
            <dd>{money(taxable.toFixed(2))}</dd>
            <dt>GST</dt>
            <dd>{money(gst.toFixed(2))}</dd>
            <dt className={styles.grand}>Total</dt>
            <dd className={styles.grand}>{money(total.toFixed(2))}</dd>
          </dl>

          {order.terms && (
            <section className={styles.terms}>
              <p className={styles.label}>Terms &amp; conditions</p>
              {order.terms}
            </section>
          )}
          {order.notes && (
            <section className={styles.terms}>
              <p className={styles.label}>Notes</p>
              {order.notes}
            </section>
          )}

          <p className={styles.sign}>Authorised signature</p>
        </article>
      )}
    </dialog>
  );
}
