/**
 * An invoice, opened beside the Invoices list (2026-11-30), in the shared
 * side-panel shape -- the Sales Order panel's.
 *
 *   Details  number, status, dates and terms, seller and buyer with GSTINs,
 *            place of supply and the tax it decides, totals
 *   Items    its lines with their tax
 *   History  when it was made, and when and why it was voided
 */

import { useState, type ReactNode } from "react";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import type { Invoice } from "../../dms/sales/api/types";
import { INVOICE_STATUS_LABEL, longDate, rupees } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/screens/Sales.module.css";

type Tab = "details" | "items" | "history";

interface InvoicePanelProps {
  invoice: Invoice;
  menu: ReactNode;
  onClose: () => void;
}

/** "IN/DLM/2627/0001" -- every saved invoice has its number. */
export function invoiceLabel(invoice: Pick<Invoice, "invoice_no">): string {
  return invoice.invoice_no;
}

export function InvoicePanel({ invoice, menu, onClose }: InvoicePanelProps) {
  const [tab, setTab] = useState<Tab>("details");
  const label = invoiceLabel(invoice);

  return (
    <DetailPanel
      label={label}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{label}</h2>
            <p className={panel.description}>{invoice.buyer_name}</p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${label} details`}>
        {(["details", "items", "history"] as const).map((id) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`invoice-tab-${id}`}
            aria-selected={tab === id}
            aria-controls={`invoice-panel-${id}`}
            className={panel.tab}
            onClick={() => setTab(id)}
          >
            {id === "details"
              ? "Details"
              : id === "items"
                ? `Items (${String(invoice.items.length)})`
                : "History"}
          </button>
        ))}
      </div>

      <div
        role="tabpanel"
        id={`invoice-panel-${tab}`}
        aria-labelledby={`invoice-tab-${tab}`}
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {tab === "details" && <DetailsTab invoice={invoice} />}
          {tab === "items" && <ItemsTab invoice={invoice} />}
          {tab === "history" && <HistoryTab invoice={invoice} />}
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

const RETURN_LABEL = { PARTIALLY_RETURNED: "Partially returned", RETURNED: "Returned" } as const;

/**
 * The payment status, and BESIDE it (never instead of it) a Returned /
 * Partially returned tag once goods on it came back (the owner, 2026-12-15).
 */
export function InvoiceStatusBadge({ invoice }: { invoice: Invoice }) {
  const returned =
    invoice.return_status && invoice.return_status !== "NONE" ? invoice.return_status : null;
  return (
    <span className={styles.statusPair}>
      <span className={styles.status} data-status={invoice.status}>
        {INVOICE_STATUS_LABEL[invoice.status]}
      </span>
      {returned && (
        <span className={styles.status} data-status={returned}>
          {RETURN_LABEL[returned]}
        </span>
      )}
    </span>
  );
}

function DetailsTab({ invoice }: { invoice: Invoice }) {
  const intra = invoice.tax_mode === "INTRA";
  return (
    <dl className={styles.details}>
      <Fact label="Status">
        <InvoiceStatusBadge invoice={invoice} />
      </Fact>
      <Fact label="Total">
        <span className={styles.amount}>{rupees(invoice.total)}</span>
      </Fact>
      <Fact label="Amount paid">
        {rupees(invoice.amount_paid ?? 0)}
        {Number(invoice.credits_applied ?? 0) > 0 &&
          ` (${rupees(invoice.credits_applied)} by credit note)`}
      </Fact>
      <Fact label="Balance due">{rupees(invoice.balance_due ?? invoice.total)}</Fact>
      <Fact label="Invoice date">{longDate(invoice.invoice_date)}</Fact>
      {invoice.po_number && <Fact label="PO number">{invoice.po_number}</Fact>}
      {invoice.tin && <Fact label="TIN">{invoice.tin}</Fact>}
      <Fact label="Sales order">{invoice.order_no ?? "None — a standalone invoice"}</Fact>
      {invoice.enquiry_no && <Fact label="Enquiry">{invoice.enquiry_no}</Fact>}
      <Fact label="Place of supply">
        {invoice.place_of_supply
          ? `${invoice.place_of_supply} (${invoice.place_of_supply_code}) · ${intra ? "CGST + SGST" : "IGST"}`
          : "—"}
      </Fact>
      <Fact label="Tax">
        {intra
          ? `CGST ${rupees(invoice.cgst)} + SGST ${rupees(invoice.sgst)}`
          : `IGST ${rupees(invoice.igst)}`}
      </Fact>
      <Fact label="Seller">{invoice.seller_name}</Fact>
      <Fact label="Seller GSTIN">{invoice.seller_gstin}</Fact>
      <Fact label="Customer">{invoice.buyer_name}</Fact>
      <Fact label="Customer GSTIN">{invoice.buyer_gstin || "Unregistered"}</Fact>
      {invoice.buyer_pan && <Fact label="Customer PAN">{invoice.buyer_pan}</Fact>}
      <Fact label="Contact">
        {[invoice.contact_person, invoice.phone, invoice.email].filter(Boolean).join(" · ")}
      </Fact>
      <Fact label="Billing address" wide>
        {invoice.billing_address}
      </Fact>
      <Fact label="Shipping address" wide>
        {invoice.shipping_address}
      </Fact>
      {invoice.bank && (
        <Fact label="Pay to" wide>
          {`${invoice.bank.bank_name} · ${invoice.bank.account_no} · ${invoice.bank.ifsc_code}`}
        </Fact>
      )}
      {invoice.status === "VOID" && (
        <Fact label="Voided" wide>
          {`${longDate(invoice.voided_at)}${invoice.void_reason ? ` · ${invoice.void_reason}` : ""}`}
        </Fact>
      )}
      {invoice.notes && (
        <Fact label="Notes" wide>
          {invoice.notes}
        </Fact>
      )}
    </dl>
  );
}

function ItemsTab({ invoice }: { invoice: Invoice }) {
  if (invoice.items.length === 0) return <p className={styles.nothing}>No lines.</p>;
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
        {invoice.items.map((item) => (
          <tr key={item.id}>
            <td>
              {item.description}
              <div className={styles.itemMeta}>
                {[item.hsn && `HSN ${item.hsn}`, `${rupees(item.rate)} each`]
                  .filter(Boolean)
                  .join(" · ")}
              </div>
            </td>
            <td className={styles.numeric}>
              {item.quantity} {item.unit}
            </td>
            <td className={styles.numeric}>
              {rupees(Number(item.cgst_amount) + Number(item.sgst_amount) + Number(item.igst_amount))}
              <div className={styles.itemMeta}>{Number(item.gst_rate)}%</div>
            </td>
            <td className={styles.numeric}>{rupees(item.total_amount)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/**
 * WHAT HAPPENED TO IT, read from the invoice itself: it is made once (numbered
 * and final) and may be voided once -- a standalone invoice has no enquiry to
 * keep a history on, so the invoice carries both moments.
 */
function HistoryTab({ invoice }: { invoice: Invoice }) {
  const when = (value: string | null) => (value ? new Date(value).toLocaleString("en-IN") : "");
  return (
    <ul className={styles.items}>
      <li className={styles.item}>
        <div className={styles.itemBody}>
          <p className={styles.itemTitle}>Created as {invoice.invoice_no}</p>
          <p className={styles.itemMeta}>{when(invoice.issued_at ?? invoice.created_at)}</p>
        </div>
      </li>
      {invoice.status === "VOID" && (
        <li className={styles.item}>
          <div className={styles.itemBody}>
            <p className={styles.itemTitle}>Voided</p>
            <p className={styles.itemMeta}>{when(invoice.voided_at)}</p>
            {invoice.void_reason && <p className={styles.itemText}>{invoice.void_reason}</p>}
          </div>
        </li>
      )}
    </ul>
  );
}
