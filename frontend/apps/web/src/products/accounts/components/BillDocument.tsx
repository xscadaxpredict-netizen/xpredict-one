/**
 * A VENDOR'S BILL AS A DOCUMENT (2026-12-15), in the invoice's paper style,
 * mirrored: the vendor at the top (who sells), us under "Bill To" (who buys).
 * Every line with HSN and its CGST + SGST or IGST, the totals with Round off and
 * the amount in words. View & Confirm shows the same paper before Create.
 */

import { useEffect, useRef } from "react";

import type { Bill } from "../api/types";
import { amountInWords } from "../../dms/shared/format/amountInWords";
import { longDate, rupees } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/components/SalesOrderDocument.module.css";
import { BILL_STATUS_LABEL } from "./billWords";

export function BillDocument({ bill, onClose }: { bill: Bill | null; onClose: () => void }) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (bill && !dialog.open) dialog.showModal();
    if (!bill && dialog.open) dialog.close();
  }, [bill]);

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      onClose={onClose}
      aria-label={bill ? `Bill ${bill.bill_no}` : "Bill"}
      data-print-document={bill ? "" : undefined}
    >
      <div className={styles.toolbar} data-print-hide>
        <button type="button" className={styles.primary} onClick={() => window.print()}>
          Print / Save as PDF
        </button>
        <button type="button" className={styles.button} onClick={onClose}>
          Close
        </button>
      </div>

      {bill && <BillPaper bill={bill} />}
    </dialog>
  );
}

/** The paper itself, shared by the print dialog and View & Confirm. */
export function BillPaper({ bill }: { bill: Bill }) {
  const intra = bill.tax_mode === "INTRA";
  return (
    <article className={styles.paper}>
      <header className={styles.top}>
        <div className={styles.from}>
          <strong>{bill.vendor_name}</strong>
          <div style={{ whiteSpace: "pre-line" }}>{bill.vendor_address}</div>
          <div>{bill.source_of_supply}</div>
          <div>{[bill.phone, bill.email].filter(Boolean).join(" · ")}</div>
          {bill.vendor_gstin && <div>GSTIN {bill.vendor_gstin}</div>}
          {bill.vendor_pan && <div>PAN {bill.vendor_pan}</div>}
        </div>
        <div>
          <h1 className={styles.docTitle}>BILL</h1>
          <p className={styles.number}># {bill.bill_no || "Numbered when created"}</p>
          <div style={{ textAlign: "right" }}>
            <span className={styles.stamp} data-status={bill.status}>
              {BILL_STATUS_LABEL[bill.status]}
            </span>
          </div>
        </div>
      </header>

      <section className={styles.parties}>
        <div>
          <p className={styles.label}>Bill To</p>
          <strong>{bill.buyer_name}</strong>
          <div style={{ whiteSpace: "pre-line" }}>{bill.buyer_address}</div>
          <div>{bill.buyer_state}</div>
          {bill.buyer_gstin && <div>GSTIN {bill.buyer_gstin}</div>}
        </div>
        <div>
          <p className={styles.label}>Vendor contact</p>
          <div>{bill.contact_person || "—"}</div>
        </div>
        <dl className={styles.meta}>
          <dt>Vendor bill #</dt>
          <dd>{bill.vendor_bill_no}</dd>
          <dt>Bill date</dt>
          <dd>{longDate(bill.bill_date)}</dd>
          {bill.po_no && (
            <>
              <dt>Purchase order</dt>
              <dd>{bill.po_no}</dd>
            </>
          )}
        </dl>
      </section>

      <table className={styles.lines}>
        <thead>
          <tr>
            <th scope="col">#</th>
            <th scope="col">Item</th>
            <th scope="col">HSN/SAC</th>
            <th scope="col" className={styles.num}>
              Qty
            </th>
            <th scope="col" className={styles.num}>
              Rate (₹)
            </th>
            <th scope="col" className={styles.num}>
              Taxable (₹)
            </th>
            <th scope="col" className={styles.num}>
              {intra ? "CGST + SGST" : "IGST"}
            </th>
            <th scope="col" className={styles.num}>
              Amount (₹)
            </th>
          </tr>
        </thead>
        <tbody>
          {bill.items.map((item, index) => (
            <tr key={item.id ?? String(index)}>
              <td>{index + 1}</td>
              <td>
                {item.item_name || item.description}
                {item.item_name && item.description && <div>{item.description}</div>}
              </td>
              <td>{item.hsn_code || "—"}</td>
              <td className={styles.num}>
                {item.quantity} {item.unit}
              </td>
              <td className={styles.num}>{rupees(item.rate)}</td>
              <td className={styles.num}>{rupees(item.taxable_amount)}</td>
              <td className={styles.num}>
                {rupees(item.gst_amount)}
                <div>{Number(item.gst_rate)}%</div>
              </td>
              <td className={styles.num}>{rupees(item.total_amount)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <dl className={styles.totals}>
        <dt>Subtotal</dt>
        <dd>{rupees(bill.subtotal)}</dd>
        {intra ? (
          <>
            <dt>CGST</dt>
            <dd>{rupees(bill.cgst)}</dd>
            <dt>SGST</dt>
            <dd>{rupees(bill.sgst)}</dd>
          </>
        ) : (
          <>
            <dt>IGST</dt>
            <dd>{rupees(bill.igst)}</dd>
          </>
        )}
        {Number(bill.round_off) !== 0 && (
          <>
            <dt>Round off</dt>
            <dd>{rupees(bill.round_off)}</dd>
          </>
        )}
        <dt className={styles.grand}>Total Amount</dt>
        <dd className={styles.grand}>{rupees(bill.total)}</dd>
      </dl>

      <section className={styles.terms}>
        <p className={styles.label}>Amount in words</p>
        {amountInWords(Number(bill.total))}
      </section>

      {bill.notes && (
        <section className={styles.terms}>
          <p className={styles.label}>Notes</p>
          {bill.notes}
        </section>
      )}
    </article>
  );
}
