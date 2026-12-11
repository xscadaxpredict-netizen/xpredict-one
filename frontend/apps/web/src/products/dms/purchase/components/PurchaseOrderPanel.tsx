import { useState, type ReactNode } from "react";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import type { PurchaseOrder } from "../api/types";
import { PAYMENT_TERMS_LABEL, PO_STATUS_LABEL, longDate, money } from "./purchaseWords";
import styles from "../../sales/screens/Sales.module.css";

type Tab = "details" | "items" | "history";

interface PurchaseOrderPanelProps {
  order: PurchaseOrder;
  menu: ReactNode;
  onClose: () => void;
}

export function POStatusBadge({ status }: { status: PurchaseOrder["status"] }) {
  return (
    <span className={styles.status} data-status={status}>
      {PO_STATUS_LABEL[status]}
    </span>
  );
}

export function PurchaseOrderPanel({ order, menu, onClose }: PurchaseOrderPanelProps) {
  const [tab, setTab] = useState<Tab>("details");

  return (
    <DetailPanel
      label={order.po_no}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{order.po_no}</h2>
            <p className={panel.description}>{order.vendor_name}</p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${order.po_no} details`}>
        <TabButton id="details" label="Details" current={tab} onSelect={setTab} />
        <TabButton
          id="items"
          label={`Items (${String(order.items.length)})`}
          current={tab}
          onSelect={setTab}
        />
        <TabButton id="history" label="History" current={tab} onSelect={setTab} />
      </div>

      <div
        role="tabpanel"
        id={`po-panel-${tab}`}
        aria-labelledby={`po-tab-${tab}`}
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {tab === "details" && <DetailsTab order={order} />}
          {tab === "items" && <ItemsTab order={order} />}
          {tab === "history" && <HistoryTab order={order} />}
        </div>
      </div>
    </DetailPanel>
  );
}

function TabButton({
  id,
  label,
  current,
  onSelect,
}: {
  id: Tab;
  label: string;
  current: Tab;
  onSelect: (tab: Tab) => void;
}) {
  return (
    <button
      type="button"
      role="tab"
      id={`po-tab-${id}`}
      aria-selected={current === id}
      aria-controls={`po-panel-${id}`}
      className={panel.tab}
      onClick={() => onSelect(id)}
    >
      {label}
    </button>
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

function DetailsTab({ order }: { order: PurchaseOrder }) {
  return (
    <dl className={styles.details}>
      <Fact label="Status">
        <POStatusBadge status={order.status} />
      </Fact>
      <Fact label="PO Date">{longDate(order.po_date)}</Fact>
      <Fact label="Owner">{order.owner?.name ?? ""}</Fact>
      <Fact label="Reference #">{order.reference_no}</Fact>
      <Fact label="Payment Terms">
        {order.payment_terms ? (PAYMENT_TERMS_LABEL[order.payment_terms] ?? order.payment_terms) : ""}
      </Fact>
      <Fact label="Source of Supply">{order.source_of_supply}</Fact>
      <Fact label="Total Amount">
        <span className={styles.amount}>{money(order.total_amount)}</span>
      </Fact>
      <Fact label="Deliver To" wide>
        <strong>{order.delivery_name}</strong>
        {order.delivery_address && (
          <div style={{ whiteSpace: "pre-line", marginTop: 4 }}>{order.delivery_address}</div>
        )}
      </Fact>
      {order.cancel_reason && (
        <Fact label="Cancel Reason" wide>
          {order.cancel_reason}
        </Fact>
      )}
      {order.notes && (
        <Fact label="Notes" wide>
          {order.notes}
        </Fact>
      )}
    </dl>
  );
}

function ItemsTab({ order }: { order: PurchaseOrder }) {
  return (
    <div className={styles.lines}>
      {order.items.map((item) => (
        <div key={item.id} className={styles.line}>
          <div className={styles.lineHead}>
            <strong>{item.item_name || item.description}</strong>
            <strong>{money(item.total_amount)}</strong>
          </div>
          <div className={styles.lineMeta}>
            Qty: {item.quantity} {item.unit || ""} × {money(item.rate)} · GST {item.gst_rate}%
            {item.hsn_code ? ` · HSN ${item.hsn_code}` : ""}
          </div>
        </div>
      ))}
    </div>
  );
}

function HistoryTab({ order }: { order: PurchaseOrder }) {
  if (order.history.length === 0) {
    return <p className={styles.empty}>No history recorded yet.</p>;
  }
  return (
    <div className={styles.lines}>
      {order.history.map((h) => (
        <div key={h.id} className={styles.line}>
          <div className={styles.lineHead}>
            <strong>{h.action}</strong>
            <span>{longDate(h.created_at.slice(0, 10))}</span>
          </div>
          <div className={styles.lineMeta}>
            {[h.actor_name, h.to_status ? `Status: ${h.to_status}` : "", h.reason]
              .filter(Boolean)
              .join(" · ")}
          </div>
        </div>
      ))}
    </div>
  );
}
