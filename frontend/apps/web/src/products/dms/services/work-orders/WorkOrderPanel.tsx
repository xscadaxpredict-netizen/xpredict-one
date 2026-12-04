/**
 * A work order, opened beside Services -> Work Orders (the owner, 2026-12-02).
 * The shared side panel: header with the number, summary and the row's own ⋮,
 * fixed tabs, the tab scrolling.
 *
 *   Details            the job (type, priority, when, its request), whose it
 *                      is (customer, assets, address), the description
 *   Services & parts   the lines and their total
 *   Appointments       (with `dms.service_appointment.view`, 2026-12-04) the
 *                      services NOT SCHEDULED yet, the work order's visits,
 *                      and "Schedule appointment" -- New Appointment with this
 *                      work order already picked
 *   History            every status move: when, who, from what, why
 */

import { useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  DetailPanel,
  listPageStyles as listStyles,
  recordPanelStyles as panel,
} from "@xpredict/ui";

import { formatDate, formatDateTime } from "../../shared/format/date";
import { formatAddress, money } from "../../sales/components/salesWords";
import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import { apiErrorMessage } from "../../shared/api/errorMessage";
import { useAppointmentServices, useAppointments } from "../appointments/hooks/useAppointments";
import {
  APPOINTMENT_STATUS_LABEL,
  appointmentFormPath,
  appointmentsPath,
  timeRange,
} from "../appointments/appointmentWords";
import { requestsPath } from "../requests/requestFormPath";
import type { WorkOrder } from "./api/workOrders";
import type { Appointment } from "../appointments/api/appointments";
import {
  PREFERRED_TIME_LABEL,
  PRIORITY_LABEL,
  REQUEST_TYPE_LABEL,
} from "../requests/requestWords";
import { WORK_ORDER_STATUS_LABEL, isOpenWorkOrder } from "./workOrderWords";
import styles from "../requests/Requests.module.css";

type Tab = "details" | "lines" | "appointments" | "history";

interface WorkOrderPanelProps {
  workOrder: WorkOrder;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  onClose: () => void;
}

export function WorkOrderPanel({ workOrder: req, menu, onClose }: WorkOrderPanelProps) {
  const [tab, setTab] = useState<Tab>("details");
  const seesAppointments = useAccess().can("dms.service_appointment.view");
  // The appointments list the Appointments screen keeps (one cache), this job's only.
  const { data: allAppointments } = useAppointments({ enabled: seesAppointments });
  const appointments = (allAppointments ?? []).filter((a) => a.work_order.id === req.id);
  const tabs: { id: Tab; label: string }[] = [
    { id: "details", label: "Details" },
    { id: "lines", label: `Services & parts (${String(req.items.length)})` },
    ...(seesAppointments
      ? [
          {
            id: "appointments" as const,
            label: allAppointments
              ? `Appointments (${String(appointments.length)})`
              : "Appointments",
          },
        ]
      : []),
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
          ) : tab === "appointments" && seesAppointments ? (
            <AppointmentsTab req={req} appointments={appointments} />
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

/**
 * What is still to book, the visits made, and the way to book the rest. The
 * "not scheduled" services come from the server (`booked_on`), which counts
 * every appointment -- including one this person may not see in the list.
 */
function AppointmentsTab({
  req,
  appointments,
}: {
  req: WorkOrder;
  appointments: Appointment[];
}) {
  const { membership } = useShellContext();
  const access = useAccess();
  const navigate = useNavigate();
  const location = useLocation();
  const hasServices = req.items.some((line) => line.line_type === "SERVICE");
  const services = useAppointmentServices({
    workOrderId: hasServices ? req.id : null,
    appointmentId: null,
  });
  const unscheduled = (services.data ?? []).filter((service) => service.booked_on === null);

  const open = isOpenWorkOrder(req.status);
  const why = !access.can("dms.service_appointment.create")
    ? "You can view appointments but not make them."
    : !open
      ? `Only an open work order gets appointments; this one is ${WORK_ORDER_STATUS_LABEL[
          req.status
        ].toLowerCase()}.`
      : !hasServices
        ? "This work order has no services: parts need no visit."
        : services.data && unscheduled.length === 0
          ? "Every service is already on an appointment."
          : null;
  const schedule = () =>
    void navigate(
      appointmentFormPath({
        orgSlug: membership.org_slug,
        workOrderId: req.id,
        back: location.pathname,
      }),
    );
  const sorted = [...appointments].sort((a, b) =>
    `${a.scheduled_date} ${a.start_time}`.localeCompare(`${b.scheduled_date} ${b.start_time}`),
  );

  return (
    <>
      <p>
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={why ? true : undefined}
          title={why ?? undefined}
          onClick={() => {
            if (!why) schedule();
          }}
        >
          Schedule appointment
        </button>
      </p>
      {why && <p className={styles.historyMeta}>{why}</p>}

      <section aria-labelledby="wo-unscheduled-heading" className={styles.panelSection}>
        <h3 id="wo-unscheduled-heading" className={styles.panelHeading}>
          Not scheduled
        </h3>
        {!hasServices ? (
          <p className={styles.historyMeta}>No services on this work order.</p>
        ) : services.isError ? (
          <p role="alert" className={styles.historyMeta}>
            {apiErrorMessage(services.error, "The services could not be loaded.")}{" "}
            <button
              type="button"
              className={styles.linkButton}
              onClick={() => void services.refetch()}
            >
              Try again
            </button>
          </p>
        ) : !services.data ? (
          <p className={styles.historyMeta}>Loading…</p>
        ) : unscheduled.length === 0 ? (
          <p className={styles.historyMeta}>Every service is on an appointment.</p>
        ) : (
          <ul className={styles.history} aria-label="Services not scheduled yet">
            {unscheduled.map((service) => (
              <li key={service.id}>
                {service.item_name || service.description}
                <span className={styles.historyMeta}>
                  {service.quantity} {service.unit}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="wo-appointments-heading" className={styles.panelSection}>
        <h3 id="wo-appointments-heading" className={styles.panelHeading}>
          Appointments
        </h3>
        {sorted.length === 0 ? (
          <p className={styles.historyMeta}>No appointments yet.</p>
        ) : (
          <table className={styles.lines}>
            <caption className={styles.visuallyHidden}>
              Appointments for {req.wo_no}
            </caption>
            <thead>
              <tr>
                <th scope="col">Appointment</th>
                <th scope="col">When</th>
                <th scope="col">Technician</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((a) => (
                <tr key={a.id}>
                  <td>
                    <Link to={`${appointmentsPath(membership.org_slug)}/${a.id}`}>{a.sa_no}</Link>
                    <span className={styles.historyMeta}>
                      {a.services.map((s) => s.item_name || s.description).join(", ")}
                    </span>
                  </td>
                  <td>
                    {formatDate(a.scheduled_date)}
                    <span className={`${styles.historyMeta} ${a.is_overdue ? styles.overdue : ""}`}>
                      {a.is_overdue ? `Overdue · ${timeRange(a)}` : timeRange(a)}
                    </span>
                  </td>
                  <td>{a.technician.name || "—"}</td>
                  <td>
                    <span className={styles.status} data-status={a.status}>
                      {APPOINTMENT_STATUS_LABEL[a.status]}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </>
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
