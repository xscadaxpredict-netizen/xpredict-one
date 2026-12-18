/**
 * A request, opened beside Services -> Requests (the owner, 2026-12-01). The
 * shared side panel: header with the number, summary and the row's own ⋮,
 * fixed tabs, the tab scrolling.
 *
 *   Details   what was asked (type, priority, raised via, when), who asked
 *             (customer, assets, address), and the description
 *   History   every status move: when, who, from what, why
 *
 * Work orders and visits join as their own tabs when they are built.
 */

import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import { formatDate, formatDateTime } from "../../../../shared/format/date";
import { formatAddress } from "../../../dms/sales/components/salesWords";
import { useShellContext } from "../../../../shell/context";
import { workOrdersPath } from "../work-orders/workOrderWords";
import type { ServiceRequest } from "./api/requests";
import {
  PREFERRED_TIME_LABEL,
  PRIORITY_LABEL,
  RAISED_VIA_LABEL,
  REQUEST_STATUS_LABEL,
  REQUEST_TYPE_LABEL,
} from "./requestWords";
import styles from "./Requests.module.css";

type Tab = "details" | "history";

interface RequestPanelProps {
  serviceRequest: ServiceRequest;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  onClose: () => void;
}

export function RequestPanel({ serviceRequest: req, menu, onClose }: RequestPanelProps) {
  const [tab, setTab] = useState<Tab>("details");
  const tabs: { id: Tab; label: string }[] = [
    { id: "details", label: "Details" },
    { id: "history", label: `History (${String(req.history.length)})` },
  ];

  return (
    <DetailPanel
      label={req.request_no}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{req.request_no}</h2>
            <p className={panel.description}>{req.summary}</p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${req.request_no} details`}>
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            id={`request-tab-${t.id}`}
            aria-selected={tab === t.id}
            aria-controls={`request-panel-${t.id}`}
            className={panel.tab}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div
        role="tabpanel"
        id={`request-panel-${tab}`}
        aria-labelledby={`request-tab-${tab}`}
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {tab === "details" ? <DetailsTab req={req} /> : <HistoryTab req={req} />}
        </div>
      </div>
    </DetailPanel>
  );
}

function DetailsTab({ req }: { req: ServiceRequest }) {
  const { membership } = useShellContext();
  return (
    <>
      <dl className={styles.details}>
        <Fact label="Status">
          <span className={styles.status} data-status={req.status}>
            {REQUEST_STATUS_LABEL[req.status]}
          </span>
          {req.is_overdue && <span className={styles.overdue}> Overdue</span>}
        </Fact>
        <Fact label="Type">{REQUEST_TYPE_LABEL[req.request_type]}</Fact>
        <Fact label="Priority">
          <span className={styles.priority} data-priority={req.priority}>
            {PRIORITY_LABEL[req.priority]}
          </span>
        </Fact>
        <Fact label="Raised via">{RAISED_VIA_LABEL[req.raised_via]}</Fact>
        <Fact label="Owner">{req.owner?.name}</Fact>
        {/* ITS WORK ORDER (2026-12-02): the request follows it. */}
        <Fact label="Work order">
          {req.work_order ? (
            <Link to={`${workOrdersPath(membership.org_slug)}/${req.work_order.id}`}>
              {req.work_order.wo_no}
            </Link>
          ) : null}
        </Fact>
        <Fact label="Due date">{req.due_date ? formatDate(req.due_date) : null}</Fact>
        <Fact label="Preferred">
          {req.preferred_date
            ? `${formatDate(req.preferred_date)}, ${PREFERRED_TIME_LABEL[req.preferred_time]}`
            : req.preferred_time !== "ANY"
              ? PREFERRED_TIME_LABEL[req.preferred_time]
              : null}
        </Fact>
        <Fact label="Raised by">
          {[req.created_by_name, formatDateTime(req.created_at)].filter(Boolean).join(", ")}
        </Fact>
        {req.status === "CANCELLED" && (
          <Fact label="Cancelled because" wide>
            {req.cancel_reason}
          </Fact>
        )}
      </dl>

      <section aria-labelledby="request-customer-heading" className={styles.panelSection}>
        <h3 id="request-customer-heading" className={styles.panelHeading}>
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

      <section aria-labelledby="request-description-heading" className={styles.panelSection}>
        <h3 id="request-description-heading" className={styles.panelHeading}>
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

function HistoryTab({ req }: { req: ServiceRequest }) {
  const entries = [...req.history].reverse();
  return (
    <ol className={styles.history} aria-label="Status history, newest first">
      {entries.map((entry, index) => (
        <li key={`${entry.at}-${String(index)}`}>
          {entry.from
            ? `${REQUEST_STATUS_LABEL[entry.from]} → ${REQUEST_STATUS_LABEL[entry.to]}`
            : `Raised as ${REQUEST_STATUS_LABEL[entry.to]}`}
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
