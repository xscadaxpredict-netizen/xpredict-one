/**
 * SERVICES -> SERVICE APPOINTMENTS (the owner, 2026-12-03): every visit you may
 * see -- yours, the ones you go on, and those below you -- in date and time
 * order, in the shared list format: a filter on the left (Upcoming by
 * default), New Appointment on the right, the topbar's search, a ⋮ per row
 * with Edit, the status moves and Delete, and an appointment opening beside
 * the list at its own address (`appointments/<id>`, `AppointmentPanel`). New
 * and Edit are their own page.
 */

import { useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { asProblem } from "@xpredict/api-client";
import {
  ConfirmDialog,
  ErrorState,
  ListFilter,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { useShellContext } from "../../../../shell/context";
import { useAccess } from "../../../../shell/access";
import { useListFilter } from "../../../../shared/useListFilter";
import { usePageSearch } from "../../../../stores/pageSearchStore";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import { formatDate } from "../../../../shared/format/date";
import { useCreateServiceReport } from "../service-reports/hooks/useServiceReports";
import { serviceReportFormPath, serviceReportsPath } from "../service-reports/serviceReportWords";
import type { Appointment } from "./api/appointments";
import {
  useAppointments,
  useDeleteAppointment,
  useSetAppointmentStatus,
} from "./hooks/useAppointments";
import { AppointmentPanel } from "./AppointmentPanel";
import { CancelAppointmentDialog } from "./CancelAppointmentDialog";
import {
  APPOINTMENT_MOVES,
  APPOINTMENT_STATUS_LABEL,
  appointmentFormPath,
  appointmentsPath,
  isOpenAppointment,
  timeRange,
} from "./appointmentWords";
import styles from "../requests/Requests.module.css";

type Filter =
  | "upcoming"
  | "today"
  | "overdue"
  | "unassigned"
  | "all"
  | "SCHEDULED"
  | "IN_PROGRESS"
  | "COMPLETED"
  | "CANCELLED";

const FILTERS = [
  { value: "upcoming", label: "Today and upcoming" },
  { value: "today", label: "Today" },
  { value: "overdue", label: "Overdue" },
  { value: "unassigned", label: "Unassigned" },
  { value: "SCHEDULED", label: "Scheduled" },
  { value: "IN_PROGRESS", label: "In Progress" },
  { value: "COMPLETED", label: "Completed" },
  { value: "CANCELLED", label: "Cancelled" },
  { value: "all", label: "All appointments" },
] as const;

const FILTER_WORD: Record<Filter, string> = {
  upcoming: "appointments today or later",
  today: "appointments today",
  overdue: "overdue appointments",
  unassigned: "open appointments with no technician",
  all: "appointments",
  SCHEDULED: "scheduled appointments",
  IN_PROGRESS: "appointments in progress",
  COMPLETED: "completed appointments",
  CANCELLED: "cancelled appointments",
};

/** Today as `YYYY-MM-DD`, the person's own day (what a date box shows). */
function todayIso(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${String(d.getFullYear())}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function keeps(a: Appointment, filter: Filter, today: string): boolean {
  if (filter === "upcoming") return isOpenAppointment(a.status) && a.scheduled_date >= today;
  // A cancelled visit is not one of today's (the Dashboard counts the same way).
  if (filter === "today") return a.scheduled_date === today && a.status !== "CANCELLED";
  if (filter === "overdue") return a.is_overdue;
  // Still to be given to somebody (2026-12-07).
  if (filter === "unassigned") return isOpenAppointment(a.status) && a.technician === null;
  if (filter === "all") return true;
  return a.status === filter;
}

export function AppointmentsScreen() {
  const { membership } = useShellContext();
  const access = useAccess();
  const canCreate = access.can("sms.service_appointment.create");
  const canUpdate = access.can("sms.service_appointment.update");
  // STARTING A VISIT IS NOT EDITING IT (the owner, 2026-12-26).
  const canStart = access.can("sms.service_appointment.start");
  const canDelete = access.can("sms.service_appointment.delete");
  const canCancel = access.can("sms.service_appointment.cancel");
  const canSeeReports = access.can("sms.service_report.view");
  const canWriteReport = access.can("sms.service_report.create");
  const writeReport = useCreateServiceReport();

  const { data: appointments, isPending, isError, error, refetch } = useAppointments();
  // The TOPBAR's box searches this page ("Search appointments", `NavItem.search`).
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useListFilter<Filter>(FILTERS, "upcoming");
  const [cancelling, setCancelling] = useState<Appointment | null>(null);
  const [deleting, setDeleting] = useState<Appointment | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const move = useSetAppointmentStatus();
  const remove = useDeleteAppointment();

  const { appointmentId } = useParams<{ appointmentId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = appointmentsPath(membership.org_slug);
  const openForm = (id?: string) =>
    void navigate(
      appointmentFormPath({ orgSlug: membership.org_slug, appointmentId: id, back: pathname }),
    );

  const today = todayIso();
  const shown = appointments?.filter((a) => keeps(a, filter, today) && matches(a, query));
  const selected = appointmentId ? appointments?.find((a) => a.id === appointmentId) : undefined;

  const moveTo = (a: Appointment, to: Appointment["status"]) => {
    if (to === "CANCELLED") {
      setCancelling(a);
      return;
    }
    move.mutate(
      { appointmentId: a.id, status: to },
      { onError: (err) => setFailure(apiErrorMessage(err, "The appointment was not changed.")) },
    );
  };

  /**
   * A VISIT IS COMPLETED BY SIGNING ITS SERVICE REPORT (2026-12-08): write it
   * (a visit in progress) and open its form, or open the one there is.
   */
  const reportItem = (a: Appointment) => {
    if (a.report) {
      const report = a.report;
      return [
        {
          label: report.status === "SIGNED" ? "Open signed service report" : "Open service report",
          disabled: !canSeeReports,
          onSelect: () => void navigate(`${serviceReportsPath(membership.org_slug)}/${report.id}`),
        },
      ];
    }
    if (a.status !== "IN_PROGRESS") return [];
    return [
      {
        label: "Write service report",
        disabled: !canWriteReport || writeReport.isPending,
        onSelect: () =>
          writeReport.mutate(a.id, {
            onSuccess: (report) =>
              void navigate(
                serviceReportFormPath({
                  orgSlug: membership.org_slug,
                  reportId: report.id,
                  back: `${serviceReportsPath(membership.org_slug)}/${report.id}`,
                }),
              ),
            onError: (err) =>
              setFailure(apiErrorMessage(err, "The service report was not written.")),
          }),
      },
    ];
  };

  const confirmDelete = () => {
    if (!deleting) return;
    const gone = deleting;
    remove.mutate(gone.id, {
      onSuccess: () => {
        setDeleting(null);
        if (gone.id === appointmentId) void navigate(basePath);
      },
      onError: (err) => {
        setDeleting(null);
        setFailure(apiErrorMessage(err, "The appointment was not deleted."));
      },
    });
  };

  /** The ⋮ of a row, and of the open appointment's panel. */
  const menu = (a: Appointment) => (
    <RowMenu
      label={`More actions for ${a.sa_no}`}
      items={[
        {
          label: "Edit",
          disabled: !canUpdate || !isOpenAppointment(a.status),
          onSelect: () => openForm(a.id),
        },
        ...reportItem(a),
        ...APPOINTMENT_MOVES[a.status].map((step) => ({
          label: step.label,
          disabled:
            step.to === "CANCELLED"
              ? !canCancel
              : step.to === "IN_PROGRESS"
                ? // Nobody starts a visit nobody is going on (2026-12-07).
                  !canStart || a.technician === null
                : !canUpdate,
          onSelect: () => moveTo(a, step.to),
        })),
        {
          label: "Delete",
          disabled: !canDelete || a.status !== "SCHEDULED",
          onSelect: () => setDeleting(a),
        },
      ]}
      note={
        canUpdate || canStart || canCancel || canDelete
          ? a.status === "IN_PROGRESS"
            ? "The visit is completed by signing its service report."
            : a.status === "COMPLETED"
              ? "To change it, reopen its service report."
              : isOpenAppointment(a.status)
                ? undefined
                : "Restore it to change it."
          : "You can view appointments but not change them."
      }
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Service Appointments</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="appointments-filter" value={filter} options={FILTERS} onChange={setFilter} />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 appointment" : `${String(shown.length)} appointments`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          title={canCreate ? undefined : "You can view appointments but not make them."}
          onClick={() => {
            if (canCreate) openForm();
          }}
        >
          <PlusIcon />
          New Appointment
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton
              label="appointments"
              columns={[240, 200, 150, 160, 200, 110, 56]}
              rows={6}
            />
          )}

          {isError && (
            <ErrorState
              title="Could not load appointments"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Service appointments. Select one to see its details.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Appointment</th>
                    <th scope="col">Customer</th>
                    <th scope="col">When</th>
                    <th scope="col">Technician</th>
                    <th scope="col">Services</th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((a) => (
                    <AppointmentRow
                      key={a.id}
                      appointment={a}
                      basePath={basePath}
                      isOpen={a.id === selected?.id}
                      onSelect={() => void navigate(`${basePath}/${a.id}`)}
                      menu={menu(a)}
                    />
                  ))}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {appointments && appointments.length === 0
                    ? "No appointments yet. Schedule one for a work order's services."
                    : query.trim()
                      ? `No ${FILTER_WORD[filter]} match “${query.trim()}”.`
                      : `No ${FILTER_WORD[filter]}.`}
                </p>
              )}
            </div>
          )}

          {appointmentId && appointments && !selected && (
            <p className={listStyles.missing} role="status">
              That appointment does not exist.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all appointments
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <AppointmentPanel
              key={selected.id}
              appointment={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      <CancelAppointmentDialog target={cancelling} onClose={() => setCancelling(null)} />

      <ConfirmDialog
        open={deleting !== null}
        title="Delete appointment?"
        message={
          deleting
            ? `${deleting.sa_no} on ${formatDate(deleting.scheduled_date)} will be deleted, and its services become free to book. This cannot be undone.`
            : ""
        }
        confirmLabel={remove.isPending ? "Deleting…" : "Delete"}
        intent="danger"
        onConfirm={confirmDelete}
        onCancel={() => setDeleting(null)}
      />

      <ConfirmDialog
        open={failure !== null}
        title="Appointment not changed"
        message={failure ?? ""}
        confirmLabel="OK"
        intent="primary"
        onConfirm={() => setFailure(null)}
        onCancel={() => setFailure(null)}
      />
    </div>
  );
}

// ---- Row -------------------------------------------------------------------

function AppointmentRow({
  appointment: a,
  basePath,
  isOpen: open,
  onSelect,
  menu,
}: {
  appointment: Appointment;
  basePath: string;
  isOpen: boolean;
  onSelect: () => void;
  menu: ReactNode;
}) {
  const [first, ...more] = a.services;
  return (
    <tr className={listStyles.row} data-open={open || undefined} onClick={onSelect}>
      <th scope="row">
        <div className={listStyles.stack}>
          <Link
            to={`${basePath}/${a.id}`}
            className={listStyles.primary}
            aria-current={open ? "page" : undefined}
            onClick={(event) => event.stopPropagation()}
          >
            {a.sa_no}
          </Link>
          <span className={listStyles.sub}>
            {a.work_order.wo_no} · {a.work_order.summary}
          </span>
        </div>
      </th>
      <td>
        <div className={listStyles.stack}>
          <span>{a.customer.name}</span>
          {a.address.city && <span className={listStyles.sub}>{a.address.city}</span>}
        </div>
      </td>
      <td>
        <div className={listStyles.stack}>
          <span className={styles.nowrap}>{formatDate(a.scheduled_date)}</span>
          <span className={`${listStyles.sub} ${a.is_overdue ? styles.overdue : ""}`}>
            {a.is_overdue ? `Overdue · ${timeRange(a)}` : timeRange(a)}
          </span>
        </div>
      </td>
      <td>
        {a.technician ? a.technician.name : <span className={styles.overdue}>Unassigned</span>}
      </td>
      <td>
        {first ? (
          <div className={listStyles.stack}>
            <span>{first.item_name}</span>
            {more.length > 0 && (
              <span className={listStyles.sub}>and {String(more.length)} more</span>
            )}
          </div>
        ) : (
          "—"
        )}
      </td>
      <td>
        <span className={styles.status} data-status={a.status}>
          {APPOINTMENT_STATUS_LABEL[a.status]}
        </span>
      </td>
      <td className={listStyles.actions} onClick={(event) => event.stopPropagation()}>
        {menu}
      </td>
    </tr>
  );
}

/** Case-insensitive, across number, work order, customer, technician, services and city. */
function matches(a: Appointment, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [
    a.sa_no,
    a.work_order.wo_no,
    a.work_order.summary,
    a.customer.name,
    a.technician?.name ?? "unassigned",
    a.address.city,
    ...a.services.map((s) => s.item_name),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase()
    .includes(needle);
}

function PlusIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <path d="M8 3v10M3 8h10" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
    </svg>
  );
}
