import { useState, type ReactNode } from "react";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import { longDate, rupees } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/screens/Sales.module.css";
import type { SalesReturn, SalesReturnStatus } from "../api/types";

type Tab = "details" | "items";

export const SALES_RETURN_STATUS_LABEL: Record<SalesReturnStatus, string> = {
  DRAFT: "Draft",
  RECEIVED: "Received",
  CANCELLED: "Cancelled",
};

export function SalesReturnStatusBadge({ salesReturn }: { salesReturn: SalesReturn }) {
  return (
    <span className={styles.status} data-status={salesReturn.status}>
      {SALES_RETURN_STATUS_LABEL[salesReturn.status]}
    </span>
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

export function SalesReturnPanel({
  salesReturn,
  menu,
  onClose,
}: {
  salesReturn: SalesReturn;
  menu: ReactNode;
  onClose: () => void;
}) {
  const [tab, setTab] = useState<Tab>("details");
  const totalQty = salesReturn.items.reduce((acc, item) => acc + item.quantity, 0);

  return (
    <DetailPanel
      label={salesReturn.return_no}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{salesReturn.return_no}</h2>
            <p className={panel.description}>{salesReturn.customer_name}</p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${salesReturn.return_no} details`}>
        {(["details", "items"] as const).map((id) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`sr-tab-${id}`}
            aria-selected={tab === id}
            aria-controls={`sr-panel-${id}`}
            className={panel.tab}
            onClick={() => setTab(id)}
          >
            {id === "details" ? "Details" : `Items (${String(salesReturn.items.length)})`}
          </button>
        ))}
      </div>

      <div role="tabpanel" id={`sr-panel-${tab}`} aria-labelledby={`sr-tab-${tab}`} className={panel.panel}>
        <div className={panel.scroll}>
          {tab === "details" ? (
            <dl className={styles.details}>
              <Fact label="Status">
                <SalesReturnStatusBadge salesReturn={salesReturn} />
              </Fact>
              <Fact label="Return date">{longDate(salesReturn.return_date)}</Fact>
              <Fact label="Customer">{salesReturn.customer_name}</Fact>
              <Fact label="Invoice">{salesReturn.invoice_no || null}</Fact>
              <Fact label="Sales order">{salesReturn.order_no || null}</Fact>
              <Fact label="Returned quantity">{String(totalQty)}</Fact>
              <Fact label="Credit note">
                {salesReturn.credit_note
                  ? `${salesReturn.credit_note.credit_note_no} · ${rupees(salesReturn.credit_note.total)}${
                      Number(salesReturn.credit_note.balance_remaining) > 0
                        ? ` (${rupees(salesReturn.credit_note.balance_remaining)} left to refund or apply)`
                        : " (used in full)"
                    }`
                  : salesReturn.status === "DRAFT"
                    ? "Raised when the goods are received"
                    : null}
              </Fact>
              <Fact label="Reason" wide>
                {salesReturn.reason}
              </Fact>
              <Fact label="Notes" wide>
                {salesReturn.notes}
              </Fact>
            </dl>
          ) : (
            <table className={styles.linesTable}>
              <thead>
                <tr>
                  <th>Item</th>
                  <th>Qty</th>
                  <th>Rate</th>
                  <th>GST %</th>
                </tr>
              </thead>
              <tbody>
                {salesReturn.items.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <div>{item.description}</div>
                      {item.hsn_code && <small>HSN {item.hsn_code}</small>}
                    </td>
                    <td>
                      {item.quantity} {item.unit}
                    </td>
                    <td>{rupees(item.rate)}</td>
                    <td>{item.gst_rate}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </DetailPanel>
  );
}
