/**
 * A vendor's bill, opened beside the Bills list (2026-12-15) -- the Invoice
 * panel's shape, mirrored: the vendor sells, we buy.
 *
 *   Details  numbers (ours and the vendor's), status, date, the order it came
 *            from, vendor and us with GSTINs, the tax, totals
 *   Items    its lines with their tax
 *   History  when it was made, each payment made against it, and any void
 */

import { useState, type ReactNode } from "react";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import type { Bill } from "../api/types";
import { longDate, rupees } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/screens/Sales.module.css";
import { BILL_STATUS_LABEL } from "./billWords";

type Tab = "details" | "items" | "history";

interface BillPanelProps {
  bill: Bill;
  menu: ReactNode;
  onClose: () => void;
}

export function BillStatusBadge({ bill }: { bill: Pick<Bill, "status"> }) {
  return (
    <span className={styles.status} data-status={bill.status}>
      {BILL_STATUS_LABEL[bill.status]}
    </span>
  );
}

export function BillPanel({ bill, menu, onClose }: BillPanelProps) {
  const [tab, setTab] = useState<Tab>("details");

  return (
    <DetailPanel
      label={bill.bill_no}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{bill.bill_no}</h2>
            <p className={panel.description}>{bill.vendor_name}</p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${bill.bill_no} details`}>
        {(["details", "items", "history"] as const).map((id) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`bill-tab-${id}`}
            aria-selected={tab === id}
            aria-controls={`bill-panel-${id}`}
            className={panel.tab}
            onClick={() => setTab(id)}
          >
            {id === "details"
              ? "Details"
              : id === "items"
                ? `Items (${String(bill.items.length)})`
                : "History"}
          </button>
        ))}
      </div>

      <div
        role="tabpanel"
        id={`bill-panel-${tab}`}
        aria-labelledby={`bill-tab-${tab}`}
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {tab === "details" && <DetailsTab bill={bill} />}
          {tab === "items" && <ItemsTab bill={bill} />}
          {tab === "history" && <HistoryTab bill={bill} />}
        </div>
      </div>
    </DetailPanel>
  );
}

function Fact({ label, wide, children }: { label: string; wide?: boolean; children: ReactNode }) {
  const empty = children === null || children === undefined || children === "";
  return (
    <div className={wide ? styles.wide : undefined}>
      <dt>{label}</dt>
      <dd>{empty ? "—" : children}</dd>
    </div>
  );
}

function DetailsTab({ bill }: { bill: Bill }) {
  const intra = bill.tax_mode === "INTRA";
  return (
    <dl className={styles.details}>
      <Fact label="Status">
        <BillStatusBadge bill={bill} />
      </Fact>
      <Fact label="Total">
        <span className={styles.amount}>{rupees(bill.total)}</span>
      </Fact>
      <Fact label="Amount paid">{rupees(bill.amount_paid)}</Fact>
      <Fact label="Balance due">{rupees(bill.balance_due)}</Fact>
      <Fact label="Vendor's bill number">{bill.vendor_bill_no}</Fact>
      <Fact label="Bill date">{longDate(bill.bill_date)}</Fact>
      <Fact label="Purchase order">{bill.po_no || "None — a standalone bill"}</Fact>
      <Fact label="Tax">
        {intra
          ? `CGST ${rupees(bill.cgst)} + SGST ${rupees(bill.sgst)}`
          : `IGST ${rupees(bill.igst)}`}
      </Fact>
      <Fact label="Vendor">{bill.vendor_name}</Fact>
      <Fact label="Vendor GSTIN">{bill.vendor_gstin || "Unregistered"}</Fact>
      {bill.vendor_pan && <Fact label="Vendor PAN">{bill.vendor_pan}</Fact>}
      <Fact label="Source of supply">{bill.source_of_supply}</Fact>
      <Fact label="Contact">
        {[bill.contact_person, bill.phone, bill.email].filter(Boolean).join(" · ")}
      </Fact>
      <Fact label="Vendor address" wide>
        {bill.vendor_address}
      </Fact>
      <Fact label="Billed to">{bill.buyer_name}</Fact>
      <Fact label="Our GSTIN">{bill.buyer_gstin}</Fact>
      {bill.status === "VOID" && (
        <Fact label="Voided" wide>
          {`${longDate(bill.voided_at)}${bill.void_reason ? ` · ${bill.void_reason}` : ""}`}
        </Fact>
      )}
      {bill.notes && (
        <Fact label="Notes" wide>
          {bill.notes}
        </Fact>
      )}
    </dl>
  );
}

function ItemsTab({ bill }: { bill: Bill }) {
  if (bill.items.length === 0) return <p className={styles.nothing}>No lines.</p>;
  return (
    <table className={styles.miniTable}>
      <thead>
        <tr>
          <th scope="col">Item</th>
          <th scope="col" className={styles.numeric}>
            Qty
          </th>
          <th scope="col" className={styles.numeric}>
            Tax
          </th>
          <th scope="col" className={styles.numeric}>
            Amount
          </th>
        </tr>
      </thead>
      <tbody>
        {bill.items.map((item, index) => (
          <tr key={item.id ?? String(index)}>
            <td>
              {item.item_name || item.description}
              <div className={styles.itemMeta}>
                {[item.hsn_code && `HSN ${item.hsn_code}`, `${rupees(item.rate)} each`]
                  .filter(Boolean)
                  .join(" · ")}
              </div>
            </td>
            <td className={styles.numeric}>
              {item.quantity} {item.unit}
            </td>
            <td className={styles.numeric}>
              {rupees(item.gst_amount)}
              <div className={styles.itemMeta}>{Number(item.gst_rate)}%</div>
            </td>
            <td className={styles.numeric}>{rupees(item.total_amount)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Made once (numbered and final), its payments, voided at most once -- all read from the bill. */
function HistoryTab({ bill }: { bill: Bill }) {
  const when = (value: string | null) => (value ? new Date(value).toLocaleString("en-IN") : "");
  return (
    <ul className={styles.items}>
      <li className={styles.item}>
        <div className={styles.itemBody}>
          <p className={styles.itemTitle}>Created as {bill.bill_no}</p>
          <p className={styles.itemMeta}>{when(bill.created_at)}</p>
        </div>
      </li>
      {(bill.payments ?? []).map((p) => (
        <li key={p.payment_id} className={styles.item}>
          <div className={styles.itemBody}>
            <p className={styles.itemTitle}>
              {p.status === "VOID" ? "Payment voided" : "Paid"} {rupees(p.amount)} · {p.payment_no}
            </p>
            <p className={styles.itemMeta}>{longDate(p.payment_date)}</p>
          </div>
        </li>
      ))}
      {bill.status === "VOID" && (
        <li className={styles.item}>
          <div className={styles.itemBody}>
            <p className={styles.itemTitle}>Voided</p>
            <p className={styles.itemMeta}>{when(bill.voided_at)}</p>
            {bill.void_reason && <p className={styles.itemText}>{bill.void_reason}</p>}
          </div>
        </li>
      )}
    </ul>
  );
}
