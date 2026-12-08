/**
 * A scheduled maintenance opened beside Services -> Scheduled Maintenance (the
 * owner, 2026-12-07). The shared side panel: header with the number, the asset
 * and the row's own ⋮, fixed tabs (those that do not fit go into a ⋮).
 *
 *   Details      status, plan, customer, asset, how often, the next visit, the
 *                responsible person (the daily run makes each visit in their name)
 *   Work order   what each visit's work order says -- summary, type, priority,
 *                description -- and the services and parts it carries
 *   Appointment  what each visit's appointment says: the time and the notes
 *                (no technician -- picked on each appointment)
 *   Visits       every date, worked out by the server, and the work order made
 *                for it (named only when the person may see it); a passed date
 *                with nothing made is MISSED (Q122) and offers Make it now and
 *                Skip; a skipped one says why and offers Undo skip (2026-12-08)
 *   History      made, cancelled, taken back: when, who, why
 *
 * The two templates have a tab each (the owner, 2026-12-07), not sections of
 * Details.
 */

import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import { apiErrorMessage } from "../../shared/api/errorMessage";
import { formatDate, formatDateTime } from "../../shared/format/date";
import { OverflowTabs, type TabSpec } from "../../sales/components/OverflowTabs";
import { money } from "../../sales/components/salesWords";
import { amcPlansPath } from "../amc-plans/amcPlanWords";
import { PRIORITY_LABEL, REQUEST_TYPE_LABEL } from "../requests/requestWords";
import { WORK_ORDER_STATUS_LABEL, workOrdersPath } from "../work-orders/workOrderWords";
import type { MaintenanceHistoryEntry, MaintenanceSchedule } from "./api/maintenanceSchedules";
import { useMaintenanceVisitAction } from "./hooks/useMaintenanceSchedules";
import { MissedVisitDialog, type MissedVisitTarget } from "./MissedVisitDialog";
import {
  SHOWN_STATE_LABEL,
  howOftenLine,
  shownState,
  stoppedWhy,
  timeWindow,
} from "./maintenanceWords";
import styles from "../requests/Requests.module.css";

type Tab = "details" | "work_order" | "appointment" | "visits" | "history";

interface MaintenancePanelProps {
  schedule: MaintenanceSchedule;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  onClose: () => void;
}

export function MaintenancePanel({ schedule, menu, onClose }: MaintenancePanelProps) {
  const [tab, setTab] = useState<Tab>("details");
  const tabs: TabSpec<Tab>[] = [
    { id: "details", label: "Details" },
    { id: "work_order", label: "Work order" },
    { id: "appointment", label: "Appointment" },
    { id: "visits", label: `Visits (${String(schedule.visits.length)})` },
    { id: "history", label: `History (${String(schedule.history.length)})` },
  ];

  return (
    <DetailPanel
      label={schedule.sm_no}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{schedule.sm_no}</h2>
            <p className={panel.description}>{schedule.asset.name}</p>
          </div>
          {menu}
        </>
      }
    >
      <OverflowTabs
        tabs={tabs}
        current={tab}
        onSelect={setTab}
        label={`${schedule.sm_no} details`}
        idPrefix="sm"
      />

      <div
        role="tabpanel"
        id={`sm-panel-${tab}`}
        aria-labelledby={`sm-tab-${tab}`}
        className={panel.panel}
      >
        <div className={panel.scroll}>
          {tab === "details" ? (
            <DetailsTab schedule={schedule} />
          ) : tab === "work_order" ? (
            <WorkOrderTab schedule={schedule} />
          ) : tab === "appointment" ? (
            <AppointmentTab schedule={schedule} />
          ) : tab === "visits" ? (
            <VisitsTab schedule={schedule} />
          ) : (
            <HistoryTab schedule={schedule} />
          )}
        </div>
      </div>
    </DetailPanel>
  );
}

function DetailsTab({ schedule }: { schedule: MaintenanceSchedule }) {
  const { membership } = useShellContext();
  const state = shownState(schedule);
  return (
    <>
      <dl className={styles.details}>
        <Fact label="Status">
          <span className={styles.status} data-status={state === "STOPPED" ? "EXPIRED" : state}>
            {SHOWN_STATE_LABEL[state]}
          </span>
        </Fact>
        <Fact label="Next visit">
          {schedule.next_visit ? formatDate(schedule.next_visit) : null}
        </Fact>
        {state === "STOPPED" && (
          <Fact label="Why stopped" wide>
            {`${stoppedWhy(schedule)}, so it makes no more visits.`}
          </Fact>
        )}
        <Fact label="AMC plan">
          <Link to={`${amcPlansPath(membership.org_slug)}/${schedule.plan.id}`}>
            {schedule.plan.amc_no}
          </Link>
        </Fact>
        <Fact label="Plan period">
          {`${formatDate(schedule.plan.start_date)} – ${formatDate(schedule.plan.end_date)}`}
        </Fact>
        <Fact label="Customer">{schedule.customer.name}</Fact>
        <Fact label="Asset">
          {[schedule.asset.name, schedule.asset.serial_number].filter(Boolean).join(" · ")}
        </Fact>
        <Fact label="How often" wide>
          {howOftenLine(schedule)}
        </Fact>
        <Fact label="Responsible person">
          {schedule.responsible?.name ?? null}
        </Fact>
        <Fact label="Visits are made" wide>
          Automatically, two days before each visit: a work order and an unassigned
          appointment, in the responsible person's name.
        </Fact>
        <Fact label="Made by">
          {[schedule.created_by_name, formatDateTime(schedule.created_at)]
            .filter(Boolean)
            .join(", ")}
        </Fact>
        {schedule.status === "CANCELLED" && (
          <Fact label="Cancelled because" wide>
            {schedule.cancel_reason}
          </Fact>
        )}
      </dl>
    </>
  );
}

/**
 * What each visit's work order will say, and the lines it carries -- shown as a
 * work order's are (the owner, 2026-12-07). The totals are at TODAY's catalogue
 * prices: each work order locks its own when it is made.
 */
function WorkOrderTab({ schedule }: { schedule: MaintenanceSchedule }) {
  return (
    <>
      <dl className={styles.details}>
        <Fact label="Summary" wide>
          {schedule.summary}
        </Fact>
        <Fact label="Type">{REQUEST_TYPE_LABEL[schedule.work_type]}</Fact>
        <Fact label="Priority">{PRIORITY_LABEL[schedule.priority]}</Fact>
        <Fact label="Description" wide>
          {schedule.description}
        </Fact>
      </dl>

      <section aria-labelledby="sm-items-heading" className={styles.panelSection}>
        <h3 id="sm-items-heading" className={styles.panelHeading}>
          {`Services & parts (${String(schedule.items.length)})`}
        </h3>
        <ItemsTable schedule={schedule} />
      </section>
    </>
  );
}

/** What each visit's appointment will say. No technician: picked on each appointment. */
function AppointmentTab({ schedule }: { schedule: MaintenanceSchedule }) {
  return (
    <dl className={styles.details}>
      <Fact label="Time">{timeWindow(schedule)}</Fact>
      <Fact label="Technician">Assigned on each appointment</Fact>
      <Fact label="Notes" wide>
        {schedule.appointment_notes}
      </Fact>
    </dl>
  );
}

function ItemsTable({ schedule }: { schedule: MaintenanceSchedule }) {
  if (schedule.items.length === 0) {
    return <p className={styles.historyMeta}>No services or parts on the template.</p>;
  }
  return (
    <table className={styles.lines}>
      <caption className={styles.visuallyHidden}>Services and parts each visit carries</caption>
      <thead>
        <tr>
          <th scope="col">Item</th>
          <th scope="col">Type</th>
          <th scope="col">Qty</th>
          <th scope="col">Total</th>
        </tr>
      </thead>
      <tbody>
        {schedule.items.map((line) => (
          <tr key={line.id}>
            <td>
              {line.item_name}
              {line.description && (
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
            Total (with tax), at today's prices
          </th>
          <td>{money(schedule.amount)}</td>
        </tr>
      </tfoot>
    </table>
  );
}

function VisitsTab({ schedule }: { schedule: MaintenanceSchedule }) {
  const { membership } = useShellContext();
  const access = useAccess();
  // Making late, skipping and undoing all change the schedule (2026-12-08).
  const mayAct =
    access.can("dms.maintenance_schedule.update") && schedule.status !== "CANCELLED";
  const [target, setTarget] = useState<MissedVisitTarget | null>(null);
  const [failure, setFailure] = useState("");
  const undo = useMaintenanceVisitAction();
  if (schedule.visits.length === 0) {
    return <p className={styles.historyMeta}>No visits fall inside the plan's period.</p>;
  }
  const actionTitle = mayAct
    ? undefined
    : schedule.status === "CANCELLED"
      ? "The schedule is cancelled. Restore it first."
      : "You can view scheduled maintenance but not change it.";
  return (
    <>
    {failure && (
      <p role="alert" className={styles.overdue}>
        {failure}
      </p>
    )}
    <table className={styles.lines}>
      <caption className={styles.visuallyHidden}>
        Visits, worked out from the first visit date and how often
      </caption>
      <thead>
        <tr>
          <th scope="col">Visit</th>
          <th scope="col">Date</th>
          <th scope="col">Work order</th>
        </tr>
      </thead>
      <tbody>
        {schedule.visits.map((visit, index) => (
          <tr key={visit.date}>
            <td>{index + 1}</td>
            <td className={styles.nowrap}>{formatDate(visit.date)}</td>
            <td>
              {visit.work_order ? (
                <>
                  <Link
                    to={`${workOrdersPath(membership.org_slug)}/${visit.work_order.id}`}
                  >
                    {visit.work_order.wo_no}
                  </Link>
                  <span className={styles.historyMeta}>
                    {WORK_ORDER_STATUS_LABEL[visit.work_order.status]}
                  </span>
                </>
              ) : visit.made ? (
                "Made (not yours to see)"
              ) : visit.missed ? (
                <>
                  <span className={styles.overdue}>
                    Missed: its date passed with nothing made
                  </span>
                  <span className={styles.historyMeta}>
                    <button
                      type="button"
                      className={styles.linkButton}
                      disabled={!mayAct}
                      title={actionTitle}
                      onClick={() => setTarget({ schedule, date: visit.date, mode: "make" })}
                    >
                      Make it now
                    </button>
                    {" · "}
                    <button
                      type="button"
                      className={styles.linkButton}
                      disabled={!mayAct}
                      title={actionTitle}
                      onClick={() => setTarget({ schedule, date: visit.date, mode: "skip" })}
                    >
                      Skip
                    </button>
                  </span>
                </>
              ) : visit.skipped ? (
                <>
                  {`Skipped: ${visit.skipped.reason}`}
                  <span className={styles.historyMeta}>
                    {[visit.skipped.by_name, formatDateTime(visit.skipped.at)]
                      .filter(Boolean)
                      .join(", ")}
                    {" · "}
                    <button
                      type="button"
                      className={styles.linkButton}
                      disabled={!mayAct || undo.isPending}
                      title={actionTitle}
                      onClick={() => {
                        setFailure("");
                        undo.mutate(
                          { scheduleId: schedule.id, date: visit.date, action: "undo_skip" },
                          {
                            onError: (err) =>
                              setFailure(apiErrorMessage(err, "The skip was not taken back.")),
                          },
                        );
                      }}
                    >
                      Undo skip
                    </button>
                  </span>
                </>
              ) : (
                "Not made yet"
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
    <MissedVisitDialog target={target} onClose={() => setTarget(null)} />
    </>
  );
}

/** A history line in plain words: made, cancelled, taken back, or a visit's change. */
function historyWord(entry: MaintenanceHistoryEntry): string {
  if (entry.event === "visit_made_late") return "Missed visit made";
  if (entry.event === "visit_skipped") return "Visit skipped";
  if (entry.event === "skip_undone") return "Skip taken back";
  if (!entry.from) return "Made";
  return entry.to === "CANCELLED" ? "Cancelled" : "Taken back";
}

function HistoryTab({ schedule }: { schedule: MaintenanceSchedule }) {
  const entries = [...schedule.history].reverse();
  return (
    <ol className={styles.history} aria-label="History, newest first">
      {entries.map((entry, index) => (
        <li key={`${entry.at}-${String(index)}`}>
          {historyWord(entry)}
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
