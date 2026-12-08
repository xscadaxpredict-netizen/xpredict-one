/**
 * SERVICES -> SCHEDULED MAINTENANCE (Zoho FSM's; the owner, 2026-12-07): every
 * standing instruction you may see -- "service this asset, under this AMC plan,
 * this often" -- in the shared list format: a filter on the left (Active by
 * default), New Scheduled Maintenance on the right, the topbar's search, a ⋮ per
 * row (Edit, Cancel / Restore, Delete), and a schedule opening beside the list
 * at its own address (`scheduled-maintenance/<id>`). New and Edit are their own
 * page.
 *
 * STOPPED is an Active schedule whose plan is cancelled or has ended: it makes
 * no more visits until the plan is restored.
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
import { usePageSearch } from "../../../../stores/pageSearchStore";
import { apiErrorMessage } from "../../shared/api/errorMessage";
import { formatDate } from "../../shared/format/date";
import { AMC_FREQUENCY_LABEL } from "../amc-plans/amcPlanWords";
import type { MaintenanceSchedule } from "./api/maintenanceSchedules";
import {
  useDeleteMaintenanceSchedule,
  useMaintenanceSchedules,
  useSetMaintenanceScheduleStatus,
} from "./hooks/useMaintenanceSchedules";
import { MaintenancePanel } from "./MaintenancePanel";
import { CancelMaintenanceDialog } from "./CancelMaintenanceDialog";
import {
  SHOWN_STATE_LABEL,
  hasMadeVisits,
  maintenanceFormPath,
  maintenancePath,
  shownState,
  stoppedWhy,
} from "./maintenanceWords";
import styles from "../requests/Requests.module.css";

type Filter = "ACTIVE" | "due" | "STOPPED" | "CANCELLED" | "all";

const FILTERS = [
  { value: "ACTIVE", label: "Active" },
  { value: "due", label: "Next visit within 30 days" },
  { value: "STOPPED", label: "Stopped (plan ended)" },
  { value: "CANCELLED", label: "Cancelled" },
  { value: "all", label: "All scheduled maintenance" },
] as const;

const FILTER_WORD: Record<Filter, string> = {
  ACTIVE: "active scheduled maintenance",
  due: "scheduled maintenance with a visit within 30 days",
  STOPPED: "stopped scheduled maintenance",
  CANCELLED: "cancelled scheduled maintenance",
  all: "scheduled maintenance",
};

/** Today as `YYYY-MM-DD`, the person's own day. */
function todayIso(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${String(d.getFullYear())}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** `YYYY-MM-DD` plus some days. */
function plusDays(iso: string, days: number): string {
  const [y, m, d] = iso.split("-").map(Number) as [number, number, number];
  return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10);
}

function keeps(schedule: MaintenanceSchedule, filter: Filter, today: string): boolean {
  if (filter === "all") return true;
  if (filter === "due") {
    return schedule.next_visit !== null && schedule.next_visit <= plusDays(today, 30);
  }
  return shownState(schedule) === filter;
}

export function MaintenanceSchedulesScreen() {
  const { membership } = useShellContext();
  const access = useAccess();
  const canCreate = access.can("dms.maintenance_schedule.create");
  const canUpdate = access.can("dms.maintenance_schedule.update");
  const canDelete = access.can("dms.maintenance_schedule.delete");
  const canCancel = access.can("dms.maintenance_schedule.cancel");

  const { data: schedules, isPending, isError, error, refetch } = useMaintenanceSchedules();
  // The TOPBAR's box searches this page (`NavItem.search`).
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useState<Filter>("ACTIVE");
  const [cancelling, setCancelling] = useState<MaintenanceSchedule | null>(null);
  const [deleting, setDeleting] = useState<MaintenanceSchedule | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const move = useSetMaintenanceScheduleStatus();
  const remove = useDeleteMaintenanceSchedule();

  const { scheduleId } = useParams<{ scheduleId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = maintenancePath(membership.org_slug);
  const openForm = (id?: string) =>
    void navigate(
      maintenanceFormPath({ orgSlug: membership.org_slug, scheduleId: id, back: pathname }),
    );

  const today = todayIso();
  const shown = schedules?.filter((s) => keeps(s, filter, today) && matches(s, query));
  const selected = scheduleId ? schedules?.find((s) => s.id === scheduleId) : undefined;

  const restore = (schedule: MaintenanceSchedule) =>
    move.mutate(
      { scheduleId: schedule.id, status: "ACTIVE" },
      {
        onError: (err) =>
          setFailure(apiErrorMessage(err, "The scheduled maintenance was not restored.")),
      },
    );

  const confirmDelete = () => {
    if (!deleting) return;
    const gone = deleting;
    remove.mutate(gone.id, {
      onSuccess: () => {
        setDeleting(null);
        if (gone.id === scheduleId) void navigate(basePath);
      },
      onError: (err) => {
        setDeleting(null);
        setFailure(apiErrorMessage(err, "The scheduled maintenance was not deleted."));
      },
    });
  };

  /** The ⋮ of a row, and of the open schedule's panel. */
  const menu = (schedule: MaintenanceSchedule) => {
    const cancelled = schedule.status === "CANCELLED";
    const made = hasMadeVisits(schedule);
    return (
      <RowMenu
        label={`More actions for ${schedule.sm_no}`}
        items={[
          {
            label: "Edit",
            disabled: !canUpdate || cancelled,
            onSelect: () => openForm(schedule.id),
          },
          cancelled
            ? { label: "Restore", disabled: !canUpdate, onSelect: () => restore(schedule) }
            : {
                label: "Cancel schedule",
                disabled: !canCancel,
                onSelect: () => setCancelling(schedule),
              },
          {
            label: "Delete",
            // Once it has made a work order it is cancelled, never deleted.
            disabled: !canDelete || made,
            onSelect: () => setDeleting(schedule),
          },
        ]}
        note={
          canUpdate || canCancel || canDelete
            ? cancelled
              ? "Restore it to change it."
              : made
                ? "It has made work orders, so it cannot be deleted; cancel it instead."
                : undefined
            : "You can view scheduled maintenance but not change it."
        }
      />
    );
  };

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Scheduled Maintenance</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter
          id="maintenance-filter"
          value={filter}
          options={FILTERS}
          onChange={setFilter}
        />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 schedule" : `${String(shown.length)} schedules`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          title={canCreate ? undefined : "You can view scheduled maintenance but not make it."}
          onClick={() => {
            if (canCreate) openForm();
          }}
        >
          <PlusIcon />
          New Scheduled Maintenance
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton
              label="Scheduled maintenance"
              columns={[220, 220, 180, 130, 110, 56]}
              rows={6}
            />
          )}

          {isError && (
            <ErrorState
              title="Could not load scheduled maintenance"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Scheduled maintenance. Select one to see its details.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Schedule</th>
                    <th scope="col">Asset</th>
                    <th scope="col">How often</th>
                    <th scope="col">Next visit</th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((schedule) => (
                    <ScheduleRow
                      key={schedule.id}
                      schedule={schedule}
                      basePath={basePath}
                      isOpen={schedule.id === selected?.id}
                      onSelect={() => void navigate(`${basePath}/${schedule.id}`)}
                      menu={menu(schedule)}
                    />
                  ))}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {schedules && schedules.length === 0
                    ? "No scheduled maintenance yet. Make one for an asset under an AMC plan."
                    : query.trim()
                      ? `No ${FILTER_WORD[filter]} matches “${query.trim()}”.`
                      : `No ${FILTER_WORD[filter]}.`}
                </p>
              )}
            </div>
          )}

          {scheduleId && schedules && !selected && (
            <p className={listStyles.missing} role="status">
              That scheduled maintenance does not exist.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all scheduled maintenance
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <MaintenancePanel
              key={selected.id}
              schedule={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      <CancelMaintenanceDialog target={cancelling} onClose={() => setCancelling(null)} />

      <ConfirmDialog
        open={deleting !== null}
        title="Delete scheduled maintenance?"
        message={
          deleting
            ? `${deleting.sm_no} for ${deleting.asset.name} will be deleted. This cannot be undone.`
            : ""
        }
        confirmLabel={remove.isPending ? "Deleting…" : "Delete"}
        intent="danger"
        onConfirm={confirmDelete}
        onCancel={() => setDeleting(null)}
      />

      <ConfirmDialog
        open={failure !== null}
        title="Scheduled maintenance not changed"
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

function ScheduleRow({
  schedule,
  basePath,
  isOpen: open,
  onSelect,
  menu,
}: {
  schedule: MaintenanceSchedule;
  basePath: string;
  isOpen: boolean;
  onSelect: () => void;
  menu: ReactNode;
}) {
  const state = shownState(schedule);
  return (
    <tr className={listStyles.row} data-open={open || undefined} onClick={onSelect}>
      <th scope="row">
        <div className={listStyles.stack}>
          <Link
            to={`${basePath}/${schedule.id}`}
            className={listStyles.primary}
            aria-current={open ? "page" : undefined}
            onClick={(event) => event.stopPropagation()}
          >
            {schedule.sm_no}
          </Link>
          <span className={listStyles.sub}>{schedule.customer.name}</span>
        </div>
      </th>
      <td>
        <div className={listStyles.stack}>
          <span>{schedule.asset.name}</span>
          <span className={listStyles.sub}>{schedule.plan.amc_no}</span>
        </div>
      </td>
      <td>
        <div className={listStyles.stack}>
          <span>{AMC_FREQUENCY_LABEL[schedule.frequency]}</span>
          <span className={listStyles.sub}>{schedule.summary}</span>
        </div>
      </td>
      <td className={styles.nowrap}>
        {schedule.next_visit ? formatDate(schedule.next_visit) : "—"}
      </td>
      <td>
        <div className={listStyles.stack}>
          <span className={styles.status} data-status={state === "STOPPED" ? "EXPIRED" : state}>
            {SHOWN_STATE_LABEL[state]}
          </span>
          {state === "STOPPED" && <span className={listStyles.sub}>{stoppedWhy(schedule)}</span>}
        </div>
      </td>
      <td className={listStyles.actions} onClick={(event) => event.stopPropagation()}>
        {menu}
      </td>
    </tr>
  );
}

/** Case-insensitive, across number, summary, plan, customer and the asset. */
function matches(schedule: MaintenanceSchedule, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [
    schedule.sm_no,
    schedule.summary,
    schedule.plan.amc_no,
    schedule.customer.name,
    schedule.asset.name,
    schedule.asset.serial_number,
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
