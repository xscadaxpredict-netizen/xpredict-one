/**
 * A sales order, opened beside the Sales Orders list (2026-11-28), in the
 * shared side-panel shape: header with its number and ⋮, fixed tabs, the tab's
 * content scrolling.
 *
 *   Details  for whom, from which quote and enquiry, dates, addresses, AMC period
 *   Items    its lines and totals
 *   History  every status change: who, when, why
 */

import { useState, type ReactNode } from "react";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import type { SalesOrder } from "../api/types";
import { useSalesOrder } from "../hooks/useSalesOrders";
import { ORDER_STATUS_LABEL, PACKING_STATUS_LABEL, QUOTE_TYPE_LABEL, longDate, money } from "./salesWords";
import { appName } from "../../../../shared/createdIn";
import styles from "../screens/Sales.module.css";

type Tab = "details" | "items" | "history";

interface SalesOrderPanelProps {
  order: SalesOrder;
  menu: ReactNode;
  onClose: () => void;
}

export function SalesOrderPanel({ order, menu, onClose }: SalesOrderPanelProps) {
  const [tab, setTab] = useState<Tab>("details");

  return (
    <DetailPanel
      label={order.order_no}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{order.order_no}</h2>
            <p className={panel.description}>{order.customer_name}</p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${order.order_no} details`}>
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
        id={`order-panel-${tab}`}
        aria-labelledby={`order-tab-${tab}`}
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {tab === "details" && <DetailsTab order={order} />}
          {tab === "items" && <ItemsTab order={order} />}
          {tab === "history" && <HistoryTab orderId={order.id} />}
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
      id={`order-tab-${id}`}
      aria-selected={current === id}
      aria-controls={`order-panel-${id}`}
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

function DetailsTab({ order }: { order: SalesOrder }) {
  const amc = order.type === "AMC";
  return (
    <dl className={styles.details}>
      <Fact label="Status">
        <span className={styles.status} data-status={order.status}>
          {ORDER_STATUS_LABEL[order.status]}
        </span>
      </Fact>
      <Fact label="Type">{QUOTE_TYPE_LABEL[order.type]}</Fact>
      <Fact label="Created in">{appName(order.source_app)}</Fact>
      <Fact label="Owner">{order.owner?.name}</Fact>
      <Fact label="Order date">{longDate(order.order_date)}</Fact>
      {amc && <Fact label="Start of service">{longDate(order.expected_date)}</Fact>}
      <Fact label="Amount">
        <span className={styles.amount}>{money(order.amount)}</span>
      </Fact>
      <Fact label="Invoice">
        {order.invoice
          ? order.invoice.invoice_no
          : order.status === "CONFIRMED"
            ? "Not invoiced yet"
            : ""}
      </Fact>
      {order.packing_status && order.packing_status !== "NOT_APPLICABLE" && (
        <Fact label="Packaging">
          <span className={styles.status} data-status={order.packing_status}>
            {PACKING_STATUS_LABEL[order.packing_status]}
          </span>
        </Fact>
      )}
      {order.quote_no ? (
        <>
          <Fact label="Quote">{`${order.quote_no} · ${order.quote_title ?? ""}`}</Fact>
          <Fact label="Enquiry">{order.enquiry_no ?? "None: made from a quote on its own"}</Fact>
        </>
      ) : (
        <>
          {/* A DIRECT order (2026-12-02). */}
          <Fact label="Made">Directly: no quote or enquiry</Fact>
          <Fact label="Reference">{order.reference_no || "—"}</Fact>
        </>
      )}
      {amc && (
        <Fact label="AMC period">
          {order.amc_start
            ? `${longDate(order.amc_start)} to ${longDate(order.amc_end)}`
            : "Set before confirming"}
        </Fact>
      )}
      {amc && <Fact label="AMC type">{order.amc_type}</Fact>}
      {amc && <Fact label="Service interval">{order.service_interval}</Fact>}
      {order.site_name && <Fact label="Site">{order.site_name}</Fact>}
      <Fact label="Company / Contact">{order.customer_name}</Fact>
      <Fact label="Contact">
        {[order.contact_person, order.phone, order.email].filter(Boolean).join(" · ")}
      </Fact>
      <Fact label="Billing address" wide>
        {order.billing_address}
      </Fact>
      <Fact label="Shipping address" wide>
        {[order.shipping_address, order.shipping_pincode].filter(Boolean).join(" ")}
      </Fact>
      {order.status === "VOID" && (
        <Fact label="Voided" wide>
          {`${longDate(order.voided_at)}${order.void_reason ? ` · ${order.void_reason}` : ""}`}
        </Fact>
      )}
      {order.terms && (
        <Fact label="Terms" wide>
          {order.terms}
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

function ItemsTab({ order }: { order: SalesOrder }) {
  if (order.items.length === 0) return <p className={styles.nothing}>No lines.</p>;
  return (
    <table className={styles.miniTable}>
      <thead>
        <tr>
          <th scope="col">Item</th>
          <th scope="col" className={styles.numeric}>
            Qty
          </th>
          <th scope="col" className={styles.numeric}>
            GST
          </th>
          <th scope="col" className={styles.numeric}>
            Amount
          </th>
        </tr>
      </thead>
      <tbody>
        {order.items.map((item) => (
          <tr key={item.id}>
            <td>
              {item.item_name || item.description}
              {item.item_name && item.description && (
                <div className={styles.itemMeta}>{item.description}</div>
              )}
              {item.hsn && <div className={styles.itemMeta}>HSN {item.hsn}</div>}
            </td>
            <td className={styles.numeric}>
              {item.quantity} {item.unit}
            </td>
            <td className={styles.numeric}>{item.gst_rate}%</td>
            <td className={styles.numeric}>{money(item.total_amount)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const HISTORY_WORDS: Record<string, string> = {
  DRAFT: "Draft",
  CONFIRMED: "Confirmed",
  INVOICED: "Invoiced",
  VOID: "Void",
  DELETED: "Deleted",
};

/** The order's own status changes, read from its detail (the list does not carry them). */
function HistoryTab({ orderId }: { orderId: string }) {
  const { data, isPending } = useSalesOrder(orderId);
  if (isPending) return <p className={styles.nothing}>Loading…</p>;
  const history = data?.history ?? [];
  if (history.length === 0) return <p className={styles.nothing}>No changes recorded.</p>;
  return (
    <ul className={styles.items}>
      {history.map((change) => (
        <li key={change.id} className={styles.item}>
          <div className={styles.itemBody}>
            <p className={styles.itemTitle}>
              {change.from_status
                ? `${HISTORY_WORDS[change.from_status] ?? change.from_status} → ${HISTORY_WORDS[change.to_status] ?? change.to_status}`
                : `Made as ${HISTORY_WORDS[change.to_status] ?? change.to_status}`}
            </p>
            <p className={styles.itemMeta}>
              {[
                new Date(change.at).toLocaleString("en-IN"),
                change.source_app ? `In ${appName(change.source_app)}` : "",
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
            {change.reason && <p className={styles.itemText}>{change.reason}</p>}
          </div>
        </li>
      ))}
    </ul>
  );
}
