/**
 * THE DELIVERY CHALLAN (2026-12-23), as GST Rule 55 asks: numbered and dated, consignor and
 * consignee with GSTIN and state code, HSN, quantity, taxable value and tax, place of
 * supply, why and how the goods move, and a signature. Printed in three copies, each on its
 * own page and marked: consignee, transporter, consigner (Rule 55(2)).
 *
 * The figures were frozen when the goods left; the transport details are the shipment's
 * latest (the e-way bill is made after the challan, from its number).
 */

import { useEffect, useRef, useState } from "react";

import { amountInWords } from "../../dms/shared/format/amountInWords";
import { longDate, rupees } from "../../dms/sales/components/salesWords";
import paper from "../../dms/sales/components/SalesOrderDocument.module.css";
import type { Challan, Shipment, ShippablePackage } from "../api/movement";
import styles from "./DeliveryChallan.module.css";

const COPIES = [
  "ORIGINAL FOR CONSIGNEE",
  "DUPLICATE FOR TRANSPORTER",
  "TRIPLICATE FOR CONSIGNER",
] as const;

const hasPaper = (challan: Shipment["challan"]): challan is Challan => "consignor" in challan;

export function DeliveryChallan({
  pkg,
  onClose,
}: {
  pkg: ShippablePackage | null;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [which, setWhich] = useState("all");

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (pkg && !dialog.open) dialog.showModal();
    if (!pkg && dialog.open) dialog.close();
  }, [pkg]);

  const shipment = pkg?.shipment;
  const challan = shipment?.challan;
  return (
    <dialog
      ref={ref}
      className={`${paper.dialog} ${styles.dialog}`}
      onClose={onClose}
      aria-label={shipment ? `Delivery challan ${shipment.challan_no ?? ""}` : "Delivery challan"}
      data-print-document={pkg ? "" : undefined}
    >
      <div className={paper.toolbar} data-print-hide>
        <label className={styles.copies}>
          Copies
          <select value={which} onChange={(e) => setWhich(e.target.value)}>
            <option value="all">All three</option>
            {COPIES.map((copy) => (
              <option key={copy} value={copy}>
                {copy.charAt(0) + copy.slice(1).toLowerCase()}
              </option>
            ))}
          </select>
        </label>
        <button type="button" className={paper.primary} onClick={() => window.print()}>
          Print / Save as PDF
        </button>
        <button type="button" className={paper.button} onClick={onClose}>
          Close
        </button>
      </div>
      {pkg &&
        shipment &&
        (challan && hasPaper(challan) ? (
          COPIES.filter((copy) => which === "all" || copy === which).map((copy) => (
            <ChallanPaper key={copy} copy={copy} pkg={pkg} shipment={shipment} challan={challan} />
          ))
        ) : (
          <p className={styles.missing}>
            This package was shipped before delivery challans were numbered, so it has none.
          </p>
        ))}
    </dialog>
  );
}

function ChallanPaper({
  copy,
  pkg,
  shipment,
  challan,
}: {
  copy: string;
  pkg: ShippablePackage;
  shipment: Shipment;
  challan: Challan;
}) {
  const { consignor, consignee } = challan;
  const intra = challan.tax_mode === "INTRA";
  const taxed = challan.is_supply;
  const quantity = challan.lines.reduce((sum, line) => sum + line.quantity, 0);
  return (
    <article className={styles.paper}>
      <p className={styles.copy}>{copy}</p>
      <div className={styles.head}>
        <h1>{consignor.name}</h1>
        <p className={styles.lines}>{consignor.address}</p>
        <p>
          State: {consignor.state} · Code: {consignor.state_code}
          {consignor.phone && ` · Phone: ${consignor.phone}`}
          {consignor.email && ` · ${consignor.email}`}
        </p>
        <p>
          <strong>GSTIN: {consignor.gstin}</strong>
          {consignor.pan && ` · PAN: ${consignor.pan}`}
        </p>
      </div>
      <div className={styles.title}>
        <h2>DELIVERY CHALLAN</h2>
        <p>[Issued under Rule 55 of the Central Goods and Services Tax Rules, 2017]</p>
      </div>

      <div className={styles.grid}>
        <Facts
          rows={[
            ["Challan No.", <strong key="no">{shipment.challan_no}</strong>],
            ["Challan date", longDate(shipment.shipped_on)],
            ["Reason for transport", shipment.reason_label],
            ["Place of supply", `${challan.place_of_supply} (${challan.place_of_supply_code})`],
            ["Sales order", `${challan.order_no}, ${longDate(challan.order_date)}`],
            ["Customer reference", challan.customer_reference],
            [
              "Tax invoice",
              challan.invoice_no
                ? `${challan.invoice_no}, ${longDate(challan.invoice_date)}`
                : taxed
                  ? "To be issued after delivery"
                  : "",
            ],
          ]}
        />
        <Facts
          rows={[
            ["Mode of transport", shipment.mode_label],
            ["Transporter", shipment.transporter],
            ["Transporter ID", shipment.transporter_id],
            ["Vehicle No.", shipment.vehicle_no],
            [
              "LR / RR / AWB No.",
              [shipment.lr_no, shipment.lr_date && longDate(shipment.lr_date)]
                .filter(Boolean)
                .join(", "),
            ],
            ["E-way bill No.", shipment.eway_bill_no],
            [
              "Packages / weight",
              [pkg.package_no, shipment.boxes && `${String(shipment.boxes)} boxes`, shipment.weight]
                .filter(Boolean)
                .join(" · "),
            ],
          ]}
        />
        <div className={styles.party}>
          <p className={styles.label}>Consignee (Bill to)</p>
          <strong>{consignee.name}</strong>
          <p className={styles.lines}>{consignee.billing_address}</p>
          <p>GSTIN: {consignee.gstin || "Unregistered"}</p>
          {consignee.gstin && <p>State code: {consignee.gstin.slice(0, 2)}</p>}
        </div>
        <div className={styles.party}>
          <p className={styles.label}>Ship to</p>
          <strong>{consignee.name}</strong>
          <p className={styles.lines}>{consignee.shipping_address}</p>
          <p>
            {[consignee.contact_person, consignee.phone && `Phone: ${consignee.phone}`]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>
      </div>

      <table className={styles.table}>
        <thead>
          <tr>
            <th>Sl.</th>
            <th className={styles.wide}>Description of goods</th>
            <th>HSN</th>
            <th>Qty</th>
            <th>Unit</th>
            <th>Rate (₹)</th>
            <th>Taxable value (₹)</th>
            {taxed && intra && (
              <>
                <th>CGST (₹)</th>
                <th>SGST (₹)</th>
              </>
            )}
            {taxed && !intra && <th>IGST (₹)</th>}
            <th>Total (₹)</th>
          </tr>
        </thead>
        <tbody>
          {challan.lines.map((line, index) => (
            <tr key={index}>
              <td>{index + 1}</td>
              <td className={styles.wide}>{line.description}</td>
              <td>{line.hsn || "—"}</td>
              <td className={styles.num}>{line.quantity}</td>
              <td>{line.unit}</td>
              <td className={styles.num}>{amount(line.rate)}</td>
              <td className={styles.num}>{amount(line.taxable)}</td>
              {taxed && intra && (
                <>
                  <Tax value={line.cgst} rate={Number(line.gst_rate) / 2} />
                  <Tax value={line.sgst} rate={Number(line.gst_rate) / 2} />
                </>
              )}
              {taxed && !intra && <Tax value={line.igst} rate={Number(line.gst_rate)} />}
              <td className={styles.num}>{amount(line.total)}</td>
            </tr>
          ))}
          <tr className={styles.sum}>
            <td colSpan={3}>Total</td>
            <td className={styles.num}>{quantity}</td>
            <td colSpan={2} />
            <td className={styles.num}>{amount(challan.subtotal)}</td>
            {taxed && intra && (
              <>
                <td className={styles.num}>{amount(challan.cgst)}</td>
                <td className={styles.num}>{amount(challan.sgst)}</td>
              </>
            )}
            {taxed && !intra && <td className={styles.num}>{amount(challan.igst)}</td>}
            <td className={styles.num}>
              {amount(Number(challan.total) - Number(challan.round_off))}
            </td>
          </tr>
        </tbody>
      </table>

      <div className={styles.worth}>
        <div>
          <p className={styles.label}>Value in words</p>
          <p>{amountInWords(Number(challan.total))}</p>
          {!taxed && <p>Not a supply: value declared for transport only, no GST charged.</p>}
        </div>
        <dl>
          {Number(challan.round_off) !== 0 && (
            <>
              <dt>Round off</dt>
              <dd>{rupees(challan.round_off)}</dd>
            </>
          )}
          <dt>Total value</dt>
          <dd>
            <strong>{rupees(challan.total)}</strong>
          </dd>
        </dl>
      </div>

      {shipment.notes && (
        <p className={styles.lines}>
          <strong>Remarks:</strong> {shipment.notes}
        </p>
      )}
      <p className={styles.declare}>
        We declare that the particulars given above are true and correct.
      </p>

      <footer className={styles.sign}>
        <div>
          <p>Goods received in good condition</p>
          <p className={styles.line}>Receiver&apos;s signature, name, date and stamp</p>
        </div>
        <div>
          <p>&nbsp;</p>
          <p className={styles.line}>Transporter / driver&apos;s signature</p>
        </div>
        <div>
          <p>For {consignor.name}</p>
          <p className={styles.line}>Authorised signatory</p>
        </div>
      </footer>
    </article>
  );
}

/** 1,20,000.00 -- the column says it is rupees. */
function amount(value: string | number): string {
  return Number(value).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function Tax({ value, rate }: { value: string; rate: number }) {
  return (
    <td className={styles.num}>
      {amount(value)}
      <small>{rate}%</small>
    </td>
  );
}

function Facts({ rows }: { rows: [string, React.ReactNode][] }) {
  return (
    <dl className={styles.facts}>
      {rows.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value || "—"}</dd>
        </div>
      ))}
    </dl>
  );
}
