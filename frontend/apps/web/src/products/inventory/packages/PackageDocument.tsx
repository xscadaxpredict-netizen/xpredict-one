import { useEffect, useRef } from "react";

import type { PackageRecord } from "../../dms/sales/api/types";
import { PACKAGE_STATUS_LABEL, longDate } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/components/SalesOrderDocument.module.css";

interface PackageDocumentProps {
  pkg: PackageRecord | null;
  onClose: () => void;
}

export function PackageDocument({ pkg, onClose }: PackageDocumentProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (pkg && !dialog.open) dialog.showModal();
    if (!pkg && dialog.open) dialog.close();
  }, [pkg]);

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      onClose={onClose}
      aria-label={pkg ? `Package Slip ${pkg.package_no}` : "Package Slip"}
      data-print-document={pkg ? "" : undefined}
    >
      <div className={styles.toolbar} data-print-hide>
        <button type="button" className={styles.primary} onClick={() => window.print()}>
          Print / Save as PDF
        </button>
        <button type="button" className={styles.button} onClick={onClose}>
          Close
        </button>
      </div>

      {pkg && <PackagePaper pkg={pkg} />}
    </dialog>
  );
}

export function PackagePaper({ pkg }: { pkg: PackageRecord }) {
  return (
    <article className={styles.paper}>
      <header className={styles.top}>
        <div className={styles.from}>
          <strong>{pkg.from_company_name || "Dispatch"}</strong>
          {pkg.from_address && <div style={{ whiteSpace: "pre-line" }}>{pkg.from_address}</div>}
          {pkg.from_phone && <div>Phone: {pkg.from_phone}</div>}
        </div>
        <div className={styles.titleBlock}>
          <h1 className={styles.docTitle}>PACKAGE SLIP</h1>
          <div className={styles.docNo} style={{ fontSize: "1.15rem", fontWeight: 700 }}>
            {pkg.package_no}
          </div>
          <div className={styles.docMeta}>
            <div>Status: {PACKAGE_STATUS_LABEL[pkg.status]}</div>
            <div>Date: {longDate(pkg.package_date)}</div>
            <div>Sales Order: {pkg.order_no}</div>
          </div>
        </div>
      </header>

      <section className={styles.parties}>
        <div>
          <div className={styles.label}>Ship To</div>
          <strong>{pkg.customer_name}</strong>
          {pkg.contact_person && <div>Attn: {pkg.contact_person}</div>}
          {pkg.phone && <div>Phone: {pkg.phone}</div>}
          <div style={{ whiteSpace: "pre-line", marginTop: 4 }}>{pkg.shipping_address || "—"}</div>
        </div>
      </section>

      <table className={styles.lines}>
        <thead>
          <tr>
            <th style={{ width: 40 }}>#</th>
            <th>Item &amp; Description</th>
            <th style={{ width: 100 }}>HSN / SAC</th>
            <th style={{ width: 80 }}>Unit</th>
            <th style={{ width: 110, textAlign: "right" }}>Qty Packed</th>
          </tr>
        </thead>
        <tbody>
          {pkg.items.map((item, idx) => (
            <tr key={item.id}>
              <td>{idx + 1}</td>
              <td>{item.description}</td>
              <td>{item.hsn_code || "—"}</td>
              <td>{item.unit || "—"}</td>
              <td style={{ textAlign: "right", fontWeight: 600 }}>{item.quantity}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <dl className={styles.totals}>
        <dt className={styles.grand}>Total quantity packed</dt>
        <dd className={styles.grand}>{pkg.total_quantity}</dd>
      </dl>

      {pkg.notes && (
        <section className={styles.terms}>
          <div className={styles.label}>Packing Notes</div>
          <div style={{ whiteSpace: "pre-line" }}>{pkg.notes}</div>
        </section>
      )}

      <footer
        className={styles.sign}
        style={{ display: "flex", justifyContent: "space-between" }}
      >
        <div>Packed By</div>
        <div>Checked By / Receiver Signature</div>
      </footer>
    </article>
  );
}
