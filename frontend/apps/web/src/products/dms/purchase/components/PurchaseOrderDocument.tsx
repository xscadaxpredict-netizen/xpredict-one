import { useEffect, useRef } from "react";

import type { PurchaseOrder } from "../api/types";
import { amountInWords } from "../../shared/format/amountInWords";
import { PAYMENT_TERMS_LABEL, PO_STATUS_LABEL, longDate, rupees } from "./purchaseWords";
import styles from "../../sales/components/SalesOrderDocument.module.css";

interface PurchaseOrderDocumentProps {
  order: PurchaseOrder | null;
  onClose: () => void;
}

export function PurchaseOrderDocument({ order, onClose }: PurchaseOrderDocumentProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (order && !dialog.open) dialog.showModal();
    if (!order && dialog.open) dialog.close();
  }, [order]);

  const handlePrint = () => {
    if (!order) return;
    const previous = document.title;
    document.title = [order.po_no, order.vendor_name]
      .filter(Boolean)
      .join(" - ")
      .replace(/[\\/:*?"<>|]/g, "-");
    const restore = () => {
      document.title = previous;
      window.removeEventListener("afterprint", restore);
    };
    window.addEventListener("afterprint", restore);
    window.print();
  };

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      onClose={onClose}
      aria-label={order ? `Purchase Order ${order.po_no}` : "Purchase Order"}
      data-print-document={order ? "" : undefined}
    >
      <div className={styles.toolbar} data-print-hide>
        <button type="button" className={styles.primary} onClick={handlePrint}>
          Print / Save as PDF
        </button>
        <button type="button" className={styles.button} onClick={onClose}>
          Close
        </button>
      </div>

      {order && <PurchaseOrderPaper order={order} />}
    </dialog>
  );
}

export function PurchaseOrderPaper({ order }: { order: PurchaseOrder }) {
  const intra = order.tax_mode === "INTRA";
  return (
    <article className={styles.paper}>
      <header className={styles.top}>
        <div className={styles.from}>
          <strong>{order.from_company_name || "Organization"}</strong>
          {order.from_address && <div style={{ whiteSpace: "pre-line" }}>{order.from_address}</div>}
          {order.from_state && <div>{order.from_state}</div>}
          <div>{[order.from_phone, order.from_email].filter(Boolean).join(" · ")}</div>
          {order.from_gst && <div>GSTIN: {order.from_gst}</div>}
          {order.from_pan && <div>PAN: {order.from_pan}</div>}
        </div>
        <div className={styles.titleBlock}>
          <h1 className={styles.docTitle}>PURCHASE ORDER</h1>
          <div className={styles.docNo}>{order.po_no}</div>
          <div className={styles.docMeta}>
            <div>Status: {PO_STATUS_LABEL[order.status]}</div>
            <div>PO Date: {longDate(order.po_date)}</div>
            {order.reference_no && <div>Ref #: {order.reference_no}</div>}
            {order.payment_terms && (
              <div>Terms: {PAYMENT_TERMS_LABEL[order.payment_terms] ?? order.payment_terms}</div>
            )}
          </div>
        </div>
      </header>

      <section className={styles.parties}>
        <div>
          <div className={styles.partyLabel}>Vendor</div>
          <strong>{order.vendor_name}</strong>
          {order.contact_person && <div>Attn: {order.contact_person}</div>}
          {order.phone && <div>Phone: {order.phone}</div>}
          {order.email && <div>{order.email}</div>}
          {order.vendor_gst && <div>GSTIN: {order.vendor_gst}</div>}
          {order.source_of_supply && <div>Source of Supply: {order.source_of_supply}</div>}
          {order.vendor_billing_address && (
            <div style={{ whiteSpace: "pre-line", marginTop: 4 }}>
              {order.vendor_billing_address}
            </div>
          )}
        </div>
        <div>
          <div className={styles.partyLabel}>Deliver To</div>
          <strong>{order.delivery_name || order.from_company_name}</strong>
          {order.delivery_phone && <div>Phone: {order.delivery_phone}</div>}
          {order.delivery_address && (
            <div style={{ whiteSpace: "pre-line", marginTop: 4 }}>{order.delivery_address}</div>
          )}
        </div>
      </section>

      <table className={styles.items}>
        <thead>
          <tr>
            <th style={{ width: 36 }}>#</th>
            <th>Item &amp; Description</th>
            <th style={{ width: 88 }}>HSN/SAC</th>
            <th style={{ width: 64, textAlign: "right" }}>Qty</th>
            <th style={{ width: 92, textAlign: "right" }}>Rate</th>
            <th style={{ width: 64, textAlign: "right" }}>GST</th>
            <th style={{ width: 108, textAlign: "right" }}>Amount</th>
          </tr>
        </thead>
        <tbody>
          {order.items.map((item, idx) => (
            <tr key={item.id}>
              <td>{idx + 1}</td>
              <td>
                <strong>{item.item_name}</strong>
                {item.description && (
                  <div style={{ fontSize: "0.85em", color: "#52525b" }}>{item.description}</div>
                )}
              </td>
              <td>{item.hsn_code || "—"}</td>
              <td style={{ textAlign: "right" }}>
                {item.quantity} {item.unit}
              </td>
              <td style={{ textAlign: "right" }}>{rupees(item.rate)}</td>
              <td style={{ textAlign: "right" }}>{Number(item.gst_rate)}%</td>
              <td style={{ textAlign: "right" }}>{rupees(item.total_amount)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className={styles.totals}>
        <div>
          <span>Sub Total</span>
          <span>{rupees(order.subtotal)}</span>
        </div>
        {intra ? (
          <>
            <div>
              <span>CGST</span>
              <span>{rupees(order.cgst_total)}</span>
            </div>
            <div>
              <span>SGST</span>
              <span>{rupees(order.sgst_total)}</span>
            </div>
          </>
        ) : (
          <div>
            <span>IGST</span>
            <span>{rupees(order.igst_total)}</span>
          </div>
        )}
        {Number(order.round_off) !== 0 && (
          <div>
            <span>Round Off</span>
            <span>{rupees(order.round_off)}</span>
          </div>
        )}
        <div className={styles.grandTotal}>
          <span>Total</span>
          <span>{rupees(order.total_amount)}</span>
        </div>
      </div>

      <p style={{ marginTop: 12, fontSize: "0.9em" }}>
        <strong>Amount in Words:</strong> {amountInWords(Number(order.total_amount))}
      </p>

      {(order.notes || order.terms_and_conditions) && (
        <div className={styles.terms}>
          {order.notes && (
            <div style={{ marginBottom: 8 }}>
              <strong>Notes:</strong>
              <div>{order.notes}</div>
            </div>
          )}
          {order.terms_and_conditions && (
            <div>
              <strong>Terms &amp; Conditions:</strong>
              <div>{order.terms_and_conditions}</div>
            </div>
          )}
        </div>
      )}

      <div className={styles.sign}>
        <div>For {order.from_company_name || "Organization"}</div>
        <div style={{ marginTop: 36 }}>Authorized Signatory</div>
      </div>
    </article>
  );
}
