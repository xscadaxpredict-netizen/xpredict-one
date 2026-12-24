/**
 * THE TAX INVOICE AS A DOCUMENT (2026-11-30), in the sales order's paper style:
 * who sells (with GSTIN and state), who buys (GSTIN, or unregistered), the
 * number, dates and place of supply, every line with HSN/SAC and its CGST + SGST
 * or IGST, the totals with Round off, the amount in words, where to pay, and a
 * signature line. Print (the browser's, which also saves as PDF) prints the
 * paper alone. The review page shows the same paper before Create numbers it.
 */

import { useEffect, useRef } from "react";

import type { Invoice } from "../../dms/sales/api/types";
import { amountInWords } from "../../dms/shared/format/amountInWords";
import { INVOICE_STATUS_LABEL, longDate, rupees } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/components/SalesOrderDocument.module.css";

interface InvoiceDocumentProps {
  invoice: Invoice | null;
  onClose: () => void;
}

export function InvoiceDocument({ invoice, onClose }: InvoiceDocumentProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (invoice && !dialog.open) dialog.showModal();
    if (!invoice && dialog.open) dialog.close();
  }, [invoice]);

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      onClose={onClose}
      aria-label={invoice ? `Invoice ${invoice.invoice_no}` : "Invoice"}
      data-print-document={invoice ? "" : undefined}
    >
      <div className={styles.toolbar} data-print-hide>
        <button type="button" className={styles.primary} onClick={() => window.print()}>
          Print / Save as PDF
        </button>
        <button type="button" className={styles.button} onClick={onClose}>
          Close
        </button>
      </div>

      {invoice && <InvoicePaper invoice={invoice} />}
    </dialog>
  );
}

/**
 * THE PAPER ITSELF, shared by the print dialog and the review page (which
 * shows the invoice exactly as Create will save it, before it has a number).
 */
export function InvoicePaper({ invoice }: { invoice: Invoice }) {
  const intra = invoice.tax_mode === "INTRA";
  return (
    <article className={styles.paper}>
      <header className={styles.top}>
        <div className={styles.from}>
          <strong>{invoice.seller_name}</strong>
          <div style={{ whiteSpace: "pre-line" }}>{invoice.seller_address}</div>
          <div>
            {invoice.seller_state}
            {invoice.seller_state_code ? ` (${invoice.seller_state_code})` : ""}
          </div>
          <div>
            {[invoice.seller_phone, invoice.seller_email].filter(Boolean).join(" · ")}
          </div>
          {invoice.seller_gstin && <div>GSTIN {invoice.seller_gstin}</div>}
          {invoice.seller_pan && <div>PAN {invoice.seller_pan}</div>}
        </div>
        <div>
          <h1 className={styles.docTitle}>TAX INVOICE</h1>
          <p className={styles.number}># {invoice.invoice_no || "Numbered when created"}</p>
          <div style={{ textAlign: "right" }}>
            <span className={styles.stamp} data-status={invoice.status}>
              {INVOICE_STATUS_LABEL[invoice.status]}
            </span>
          </div>
        </div>
      </header>

      <section className={styles.parties}>
        <div>
          <p className={styles.label}>Bill To</p>
          <strong>{invoice.buyer_name}</strong>
          <div style={{ whiteSpace: "pre-line" }}>{invoice.billing_address}</div>
          <div>{[invoice.contact_person, invoice.phone].filter(Boolean).join(" · ")}</div>
          <div>{invoice.buyer_gstin ? `GSTIN ${invoice.buyer_gstin}` : "Unregistered"}</div>
          {invoice.buyer_pan && <div>PAN {invoice.buyer_pan}</div>}
        </div>
        <div>
          <p className={styles.label}>Ship To</p>
          <div style={{ whiteSpace: "pre-line" }}>
            {invoice.shipping_address || invoice.billing_address}
          </div>
        </div>
        <dl className={styles.meta}>
          <dt>Invoice date</dt>
          <dd>{longDate(invoice.invoice_date)}</dd>
          {invoice.po_number && (
            <>
              <dt>PO number</dt>
              <dd>{invoice.po_number}</dd>
            </>
          )}
          {invoice.tin && (
            <>
              <dt>TIN</dt>
              <dd>{invoice.tin}</dd>
            </>
          )}
          <dt>Place of supply</dt>
          <dd>
            {invoice.place_of_supply
              ? `${invoice.place_of_supply} (${invoice.place_of_supply_code})`
              : "—"}
          </dd>
          {invoice.order_no && (
            <>
              <dt>Sales order</dt>
              <dd>{invoice.order_no}</dd>
            </>
          )}
        </dl>
      </section>

      <table className={styles.lines}>
        <thead>
          <tr>
            <th scope="col">#</th>
            <th scope="col">Description</th>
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
            {intra ? (
              <>
                <th scope="col" className={styles.num}>
                  CGST
                </th>
                <th scope="col" className={styles.num}>
                  SGST
                </th>
              </>
            ) : (
              <th scope="col" className={styles.num}>
                IGST
              </th>
            )}
            <th scope="col" className={styles.num}>
              Amount (₹)
            </th>
          </tr>
        </thead>
        <tbody>
          {invoice.items.map((item, index) => {
            const half = Number(item.gst_rate) / 2;
            return (
              <tr key={item.id}>
                <td>{index + 1}</td>
                <td>{item.description}</td>
                <td>{item.hsn || "—"}</td>
                <td className={styles.num}>
                  {item.quantity} {item.unit}
                </td>
                <td className={styles.num}>{rupees(item.rate)}</td>
                <td className={styles.num}>{rupees(item.taxable_amount)}</td>
                {intra ? (
                  <>
                    <td className={styles.num}>
                      {rupees(item.cgst_amount)}
                      <div>{half}%</div>
                    </td>
                    <td className={styles.num}>
                      {rupees(item.sgst_amount)}
                      <div>{half}%</div>
                    </td>
                  </>
                ) : (
                  <td className={styles.num}>
                    {rupees(item.igst_amount)}
                    <div>{Number(item.gst_rate)}%</div>
                  </td>
                )}
                <td className={styles.num}>{rupees(item.total_amount)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>

      <dl className={styles.totals}>
        <dt>Subtotal</dt>
        <dd>{rupees(invoice.subtotal)}</dd>
        {intra ? (
          <>
            <dt>CGST</dt>
            <dd>{rupees(invoice.cgst)}</dd>
            <dt>SGST</dt>
            <dd>{rupees(invoice.sgst)}</dd>
          </>
        ) : (
          <>
            <dt>IGST</dt>
            <dd>{rupees(invoice.igst)}</dd>
          </>
        )}
        {Number(invoice.round_off) !== 0 && (
          <>
            <dt>Round off</dt>
            <dd>{rupees(invoice.round_off)}</dd>
          </>
        )}
        <dt className={styles.grand}>Total Amount</dt>
        <dd className={styles.grand}>{rupees(invoice.total)}</dd>
      </dl>

      <section className={styles.terms}>
        <p className={styles.label}>Amount in words</p>
        {amountInWords(Number(invoice.total))}
      </section>

      {invoice.bank && (
        <section className={styles.terms}>
          <p className={styles.label}>Bank Details</p>
          {invoice.bank.bank_name} · A/c {invoice.bank.account_no} · IFSC{" "}
          {invoice.bank.ifsc_code}
          {invoice.bank.branch_name ? ` · ${invoice.bank.branch_name}` : ""}
        </section>
      )}
      {invoice.terms && (
        <section className={styles.terms}>
          <p className={styles.label}>Terms &amp; conditions</p>
          {invoice.terms}
        </section>
      )}
      {invoice.notes && (
        <section className={styles.terms}>
          <p className={styles.label}>Notes</p>
          {invoice.notes}
        </section>
      )}

      <p className={styles.sign}>For {invoice.seller_name} — Authorised signature</p>
    </article>
  );
}
