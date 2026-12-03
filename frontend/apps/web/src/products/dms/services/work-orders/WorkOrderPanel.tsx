/**
 * A work order, opened beside Services -> Work Orders (the owner, 2026-12-02).
 * The shared side panel: header with the number, summary and the row's own ⋮,
 * fixed tabs, the tab scrolling.
 *
 *   Details            the job (type, priority, when, its request), whose it
 *                      is (customer, assets, address), the description
 *   Services & parts   the lines and their total
 *   History            every status move: when, who, from what, why
 *
 * Service appointments join as their own tab when they are built.
 */

import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import { formatDate, formatDateTime } from "../../shared/format/date";
import { formatAddress, money } from "../../sales/components/salesWords";
import { useShellContext } from "../../../../shell/context";
import { requestsPath } from "../requests/requestFormPath";
import type { WorkOrder } from "./api/workOrders";
import {
  PREFERRED_TIME_LABEL,
  PRIORITY_LABEL,
  REQUEST_TYPE_LABEL,
} from "../requests/requestWords";
import { WORK_ORDER_STATUS_LABEL } from "./workOrderWords";
import styles from "../requests/Requests.module.css";

type Tab = "details" | "lines" | "history";

interface WorkOrderPanelProps {
  workOrder: WorkOrder;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  onClose: () => void;
}

export function WorkOrderPanel({ workOrder: req, menu, onClose }: WorkOrderPanelProps) {
  const [tab, setTab] = useState<Tab>("details");
  const tabs: { id: Tab; label: string }[] = [
    { id: "details", label: "Details" },
    { id: "lines", label: `Services & parts (${String(req.items.length)})` },
    { id: "history", label: `History (${String(req.history.length)})` },
  ];

  return (
    <DetailPanel
      label={req.wo_no}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{req.wo_no}</h2>
            <p className={panel.description}>{req.summary}</p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${req.wo_no} details`}>
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            id={`wo-tab-${t.id}`}
            aria-selected={tab === t.id}
            aria-controls={`wo-panel-${t.id}`}
            className={panel.tab}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div
        role="tabpanel"
        id={`wo-panel-${tab}`}
        aria-labelledby={`wo-tab-${tab}`}
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {tab === "details" ? (
            <DetailsTab req={req} />
          ) : tab === "lines" ? (
            <LinesTab req={req} />
          ) : (
            <HistoryTab req={req} />
          )}
        </div>
      </div>
    </DetailPanel>
  );
}

function DetailsTab({ req }: { req: WorkOrder }) {
  const { membership } = useShellContext();
  return (
    <>
      <dl className={styles.details}>
        <Fact label="Status">
          <span className={styles.status} data-status={req.status}>
            {WORK_ORDER_STATUS_LABEL[req.status]}
          </span>
          {req.is_overdue && <span className={styles.overdue}> Overdue</span>}
        </Fact>
        <Fact label="Type">{REQUEST_TYPE_LABEL[req.work_type]}</Fact>
        <Fact label="Priority">
          <span className={styles.priority} data-priority={req.priority}>
            {PRIORITY_LABEL[req.priority]}
          </span>
        </Fact>
        <Fact label="Request">
          {req.request ? (
            <Link to={`${requestsPath(membership.org_slug)}/${req.request.id}`}>
              {req.request.request_no}
            </Link>
          ) : (
            "None: made directly"
          )}
        </Fact>
        <Fact label="Due date">{req.due_date ? formatDate(req.due_date) : null}</Fact>
        <Fact label="Preferred">
          {req.preferred_date
            ? `${formatDate(req.preferred_date)}, ${PREFERRED_TIME_LABEL[req.preferred_time]}`
            : req.preferred_time !== "ANY"
              ? PREFERRED_TIME_LABEL[req.preferred_time]
              : null}
        </Fact>
        <Fact label="Made by">
          {[req.created_by_name, formatDateTime(req.created_at)].filter(Boolean).join(", ")}
        </Fact>
        {req.status === "CANCELLED" && (
          <Fact label="Cancelled because" wide>
            {req.cancel_reason}
          </Fact>
        )}
      </dl>

      <section aria-labelledby="wo-customer-heading" className={styles.panelSection}>
        <h3 id="wo-customer-heading" className={styles.panelHeading}>
          Customer
        </h3>
        <dl className={styles.details}>
          <Fact label="Company">{req.customer?.name}</Fact>
          <Fact label="Contact">{req.contact?.name}</Fact>
          <Fact label="Assets" wide>
            {req.assets.length
              ? req.assets
                  .map((a) => [a.name, a.serial_number].filter(Boolean).join(" · "))
                  .join("\n")
              : null}
          </Fact>
          <Fact label="Address" wide>
            {formatAddress(req.address)}
          </Fact>
        </dl>
      </section>

      <section aria-labelledby="wo-description-heading" className={styles.panelSection}>
        <h3 id="wo-description-heading" className={styles.panelHeading}>
          Description
        </h3>
        <dl className={styles.details}>
          <Fact label="Description" wide>
            {req.description}
          </Fact>
        </dl>
      </section>
    </>
  );
}

function LinesTab({ req }: { req: WorkOrder }) {
  if (req.items.length === 0) {
    return <p className={styles.historyMeta}>No services or parts on this work order.</p>;
  }
  return (
    <table className={styles.lines}>
      <caption className={styles.visuallyHidden}>Services and parts</caption>
      <thead>
        <tr>
          <th scope="col">Item</th>
          <th scope="col">Type</th>
          <th scope="col">Qty</th>
          <th scope="col">Total</th>
        </tr>
      </thead>
      <tbody>
        {req.items.map((line) => (
          <tr key={line.id}>
            <td>
              {line.item_name || line.description}
              {line.item_name && line.description && (
                <span className={styles.historyMeta}>{line.description}</span>
              )}
            </td>
            <td>{line.line_type === "PART" ? "Part" : "Service"}</td>
            <td>
              {line.quantity} {line.unit}
            </td>
            <td>{money(line.total_amount)}</td>
          </tr>
        ))}
      </tbody>
      <tfoot>
        <tr>
          <th scope="row" colSpan={3}>
            Total (with tax)
          </th>
          <td>{money(req.amount)}</td>
        </tr>
      </tfoot>
    </table>
  );
}

function HistoryTab({ req }: { req: WorkOrder }) {
  const entries = [...req.history].reverse();
  return (
    <ol className={styles.history} aria-label="Status history, newest first">
      {entries.map((entry, index) => (
        <li key={`${entry.at}-${String(index)}`}>
          {entry.from
            ? `${WORK_ORDER_STATUS_LABEL[entry.from]} → ${WORK_ORDER_STATUS_LABEL[entry.to]}`
            : `Made as ${WORK_ORDER_STATUS_LABEL[entry.to]}`}
          {entry.reason && `: ${entry.reason}`}
          <span className={styles.historyMeta}>
            {[entry.by_name, formatDateTime(entry.at)].filter(Boolean).join(", ")}
          </span>
        </li>
      ))}
    </ol>
  );
}

function Fact({
  label,
  wide,
  children,
}: {
  label: string;
  wide?: boolean;
  children: ReactNode;
}) {
  const empty = children === null || children === undefined || children === "";
  return (
    <div className={wide ? styles.wide : undefined}>
      <dt>{label}</dt>
      <dd>{empty ? "—" : children}</dd>
    </div>
  );
}
