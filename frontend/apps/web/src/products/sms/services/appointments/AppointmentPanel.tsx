/**
 * A service appointment, opened beside Services -> Service Appointments (the
 * owner, 2026-12-03). The shared side panel: header with the number, the work
 * order's summary and the row's own ⋮, fixed tabs, the tab scrolling.
 *
 *   Details    when and who (date, time, technician), what for (the work
 *              order, customer, assets, address), notes
 *   Services   the work order's services this visit does
 *   History    every status move and reschedule: when, who, why
 */

import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import { formatDate, formatDateTime } from "../../../../shared/format/date";
import { formatAddress } from "../../../dms/sales/components/salesWords";
import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import { LinkIfSeen } from "../components/LinkIfSeen";
import { workOrdersPath } from "../work-orders/workOrderWords";
import { REPORT_STATUS_LABEL, serviceReportsPath } from "../service-reports/serviceReportWords";
import type { Appointment } from "./api/appointments";
import { APPOINTMENT_STATUS_LABEL, timeRange } from "./appointmentWords";
import styles from "../requests/Requests.module.css";

type Tab = "details" | "services" | "history";

interface AppointmentPanelProps {
  appointment: Appointment;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  onClose: () => void;
}

export function AppointmentPanel({ appointment: a, menu, onClose }: AppointmentPanelProps) {
  const [tab, setTab] = useState<Tab>("details");
  const tabs: { id: Tab; label: string }[] = [
    { id: "details", label: "Details" },
    { id: "services", label: `Services (${String(a.services.length)})` },
    { id: "history", label: `History (${String(a.history.length)})` },
  ];

  return (
    <DetailPanel
      label={a.sa_no}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{a.sa_no}</h2>
            <p className={panel.description}>{a.work_order.summary}</p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.tabs} role="tablist" aria-label={`${a.sa_no} details`}>
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            id={`sa-tab-${t.id}`}
            aria-selected={tab === t.id}
            aria-controls={`sa-panel-${t.id}`}
            className={panel.tab}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div
        role="tabpanel"
        id={`sa-panel-${tab}`}
        aria-labelledby={`sa-tab-${tab}`}
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {tab === "details" ? (
            <DetailsTab a={a} />
          ) : tab === "services" ? (
            <ServicesTab a={a} />
          ) : (
            <HistoryTab a={a} />
          )}
        </div>
      </div>
    </DetailPanel>
  );
}

function DetailsTab({ a }: { a: Appointment }) {
  const { membership } = useShellContext();
  const seesWorkOrders = useAccess().canSee("work_order");
  return (
    <>
      <dl className={styles.details}>
        <Fact label="Status">
          <span className={styles.status} data-status={a.status}>
            {APPOINTMENT_STATUS_LABEL[a.status]}
          </span>
          {a.is_overdue && <span className={styles.overdue}> Overdue</span>}
        </Fact>
        <Fact label="Date">{formatDate(a.scheduled_date)}</Fact>
        <Fact label="Time">{timeRange(a)}</Fact>
        <Fact label="Technician">
          {a.technician ? a.technician.name : <span className={styles.overdue}>Unassigned</span>}
        </Fact>
        <Fact label="Work order">
          <LinkIfSeen
            seen={a.work_order.in_sight && seesWorkOrders}
            to={`${workOrdersPath(membership.org_slug)}/${a.work_order.id}`}
          >
            {a.work_order.wo_no}
          </LinkIfSeen>
        </Fact>
        <Fact label="Service report">
          {a.report ? (
            <>
              <Link to={`${serviceReportsPath(membership.org_slug)}/${a.report.id}`}>
                {a.report.sr_no}
              </Link>{" "}
              ({REPORT_STATUS_LABEL[a.report.status]})
            </>
          ) : a.status === "IN_PROGRESS" ? (
            "Not written yet. The visit completes when it is signed."
          ) : null}
        </Fact>
        <Fact label="Owner">{a.owner?.name}</Fact>
        <Fact label="Made by">
          {[a.created_by_name, formatDateTime(a.created_at)].filter(Boolean).join(", ")}
        </Fact>
        {a.status === "CANCELLED" && (
          <Fact label="Cancelled because" wide>
            {a.cancel_reason}
          </Fact>
        )}
      </dl>

      <section aria-labelledby="sa-customer-heading" className={styles.panelSection}>
        <h3 id="sa-customer-heading" className={styles.panelHeading}>
          Customer
        </h3>
        <dl className={styles.details}>
          <Fact label="Customer">{a.customer.name}</Fact>
          <Fact label="Assets" wide>
            {a.assets.length
              ? a.assets
                  .map((asset) => [asset.name, asset.serial_number].filter(Boolean).join(" · "))
                  .join("\n")
              : null}
          </Fact>
          <Fact label="Address" wide>
            {formatAddress(a.address)}
          </Fact>
        </dl>
      </section>

      <section aria-labelledby="sa-notes-heading" className={styles.panelSection}>
        <h3 id="sa-notes-heading" className={styles.panelHeading}>
          Notes for the technician
        </h3>
        <dl className={styles.details}>
          <Fact label="Notes" wide>
            {a.notes}
          </Fact>
        </dl>
      </section>
    </>
  );
}

function ServicesTab({ a }: { a: Appointment }) {
  if (a.services.length === 0) {
    return <p className={styles.historyMeta}>No services on this appointment.</p>;
  }
  return (
    <table className={styles.lines}>
      <caption className={styles.visuallyHidden}>Services this visit does</caption>
      <thead>
        <tr>
          <th scope="col">Service</th>
          <th scope="col">Qty</th>
        </tr>
      </thead>
      <tbody>
        {a.services.map((service) => (
          <tr key={service.id}>
            <td>
              {service.item_name}
              {service.description && (
                <span className={styles.historyMeta}>{service.description}</span>
              )}
            </td>
            <td>
              {service.quantity} {service.unit}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function HistoryTab({ a }: { a: Appointment }) {
  const entries = [...a.history].reverse();
  return (
    <ol className={styles.history} aria-label="Status history, newest first">
      {entries.map((entry, index) => (
        <li key={`${entry.at}-${String(index)}`}>
          {!entry.from
            ? `Scheduled`
            : entry.from === entry.to
              ? "Changed"
              : `${APPOINTMENT_STATUS_LABEL[entry.from]} → ${APPOINTMENT_STATUS_LABEL[entry.to]}`}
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
