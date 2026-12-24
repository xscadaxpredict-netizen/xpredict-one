/**
 * SERVICES -> AMC PLANS (Zoho FSM's Scheduled Maintenance; the owner,
 * 2026-12-04): every maintenance contract you may see, in the shared list
 * format -- a filter on the left (Active and upcoming by default), New AMC Plan
 * on the right, the topbar's search, a ⋮ per row (Edit, Cancel / Restore,
 * Delete), and a plan opening beside the list at its own address
 * (`amc-plans/<id>`, `AmcPlanPanel`). New and Edit are their own page.
 *
 * Upcoming / Active / Expired is the server's `state`, worked out on India's
 * date; "Ending within 30 days" is a live plan whose end is that close.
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
import { useServiceAccess } from "../../../../shared/appContext";
import { useListFilter } from "../../../../shared/useListFilter";
import { usePageSearch } from "../../../../stores/pageSearchStore";
import { apiErrorMessage } from "../../../../shared/api/errorMessage";
import { formatDate } from "../../../../shared/format/date";
import type { AmcPlan } from "./api/amcPlans";
import { useAmcPlans, useDeleteAmcPlan, useSetAmcPlanStatus } from "./hooks/useAmcPlans";
import { AmcPlanPanel } from "./AmcPlanPanel";
import { CancelAmcPlanDialog } from "./CancelAmcPlanDialog";
import {
  AMC_STATE_LABEL,
  tenureLabel,
  amcPlanFormPath,
  amcPlansPath,
} from "./amcPlanWords";
import styles from "../requests/Requests.module.css";

type Filter = "live" | "ACTIVE" | "UPCOMING" | "ending" | "EXPIRED" | "CANCELLED" | "all";

const FILTERS = [
  { value: "live", label: "Active and upcoming" },
  { value: "ACTIVE", label: "Active" },
  { value: "UPCOMING", label: "Upcoming" },
  { value: "ending", label: "Ending within 30 days" },
  { value: "EXPIRED", label: "Expired" },
  { value: "CANCELLED", label: "Cancelled" },
  { value: "all", label: "All AMC plans" },
] as const;

const FILTER_WORD: Record<Filter, string> = {
  live: "active or upcoming AMC plans",
  ACTIVE: "active AMC plans",
  UPCOMING: "upcoming AMC plans",
  ending: "AMC plans ending within 30 days",
  EXPIRED: "expired AMC plans",
  CANCELLED: "cancelled AMC plans",
  all: "AMC plans",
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

function keeps(plan: AmcPlan, filter: Filter, today: string): boolean {
  if (filter === "live") return plan.state === "ACTIVE" || plan.state === "UPCOMING";
  if (filter === "ending") return plan.state === "ACTIVE" && plan.end_date <= plusDays(today, 30);
  if (filter === "all") return true;
  return plan.state === filter;
}

export function AmcPlansScreen() {
  const { membership } = useShellContext();
  const access = useServiceAccess();
  const canCreate = access.can("dms.amc_plan.create");
  const canUpdate = access.can("dms.amc_plan.update");
  const canDelete = access.can("dms.amc_plan.delete");
  const canCancel = access.can("dms.amc_plan.cancel");

  const { data: plans, isPending, isError, error, refetch } = useAmcPlans();
  // The TOPBAR's box searches this page ("Search AMC plans", `NavItem.search`).
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useListFilter<Filter>(FILTERS, "live");
  const [cancelling, setCancelling] = useState<AmcPlan | null>(null);
  const [deleting, setDeleting] = useState<AmcPlan | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const move = useSetAmcPlanStatus();
  const remove = useDeleteAmcPlan();

  const { planId } = useParams<{ planId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = amcPlansPath(membership.org_slug);
  const openForm = (id?: string) =>
    void navigate(amcPlanFormPath({ orgSlug: membership.org_slug, planId: id, back: pathname }));

  const today = todayIso();
  const shown = plans?.filter((plan) => keeps(plan, filter, today) && matches(plan, query));
  const selected = planId ? plans?.find((plan) => plan.id === planId) : undefined;

  const restore = (plan: AmcPlan) =>
    move.mutate(
      { planId: plan.id, status: "ACTIVE" },
      { onError: (err) => setFailure(apiErrorMessage(err, "The AMC plan was not restored.")) },
    );

  const confirmDelete = () => {
    if (!deleting) return;
    const gone = deleting;
    remove.mutate(gone.id, {
      onSuccess: () => {
        setDeleting(null);
        if (gone.id === planId) void navigate(basePath);
      },
      onError: (err) => {
        setDeleting(null);
        setFailure(apiErrorMessage(err, "The AMC plan was not deleted."));
      },
    });
  };

  /** The ⋮ of a row, and of the open plan's panel. */
  const menu = (plan: AmcPlan) => {
    const cancelled = plan.status === "CANCELLED";
    return (
      <RowMenu
        label={`More actions for ${plan.amc_no}`}
        items={[
          {
            label: "Edit",
            disabled: !canUpdate || cancelled,
            onSelect: () => openForm(plan.id),
          },
          cancelled
            ? { label: "Restore", disabled: !canUpdate, onSelect: () => restore(plan) }
            : { label: "Cancel plan", disabled: !canCancel, onSelect: () => setCancelling(plan) },
          {
            label: "Delete",
            // Refused by the server while a schedule hangs off it (2026-12-07): the
            // reason comes back in the failure dialog.
            disabled: !canDelete,
            onSelect: () => setDeleting(plan),
          },
        ]}
        note={
          canUpdate || canCancel || canDelete
            ? cancelled
              ? "Restore it to change it."
              : undefined
            : "You can view AMC plans but not change them."
        }
      />
    );
  };

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>AMC Plans</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="amc-plans-filter" value={filter} options={FILTERS} onChange={setFilter} />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 AMC plan" : `${String(shown.length)} AMC plans`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          title={canCreate ? undefined : "You can view AMC plans but not make them."}
          onClick={() => {
            if (canCreate) openForm();
          }}
        >
          <PlusIcon />
          New AMC Plan
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton
              label="AMC plans"
              columns={[220, 220, 150, 220, 110, 56]}
              rows={6}
            />
          )}

          {isError && (
            <ErrorState
              title="Could not load AMC plans"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  AMC plans. Select one to see its details.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">AMC plan</th>
                    <th scope="col">Assets</th>
                    <th scope="col">Type</th>
                    <th scope="col">Period</th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((plan) => (
                    <PlanRow
                      key={plan.id}
                      plan={plan}
                      basePath={basePath}
                      isOpen={plan.id === selected?.id}
                      onSelect={() => void navigate(`${basePath}/${plan.id}`)}
                      menu={menu(plan)}
                    />
                  ))}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {plans && plans.length === 0
                    ? "No AMC plans yet. Make one for a customer's assets."
                    : query.trim()
                      ? `No ${FILTER_WORD[filter]} match “${query.trim()}”.`
                      : `No ${FILTER_WORD[filter]}.`}
                </p>
              )}
            </div>
          )}

          {planId && plans && !selected && (
            <p className={listStyles.missing} role="status">
              That AMC plan does not exist.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all AMC plans
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <AmcPlanPanel
              key={selected.id}
              plan={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      <CancelAmcPlanDialog target={cancelling} onClose={() => setCancelling(null)} />

      <ConfirmDialog
        open={deleting !== null}
        title="Delete AMC plan?"
        message={
          deleting
            ? `${deleting.amc_no} for ${deleting.customer.name} will be deleted, and its assets are no longer under AMC. This cannot be undone.`
            : ""
        }
        confirmLabel={remove.isPending ? "Deleting…" : "Delete"}
        intent="danger"
        onConfirm={confirmDelete}
        onCancel={() => setDeleting(null)}
      />

      <ConfirmDialog
        open={failure !== null}
        title="AMC plan not changed"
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

function PlanRow({
  plan,
  basePath,
  isOpen: open,
  onSelect,
  menu,
}: {
  plan: AmcPlan;
  basePath: string;
  isOpen: boolean;
  onSelect: () => void;
  menu: ReactNode;
}) {
  const [first, ...more] = plan.assets;
  const endingSoon = plan.state === "ACTIVE" && plan.end_date <= plusDays(todayIso(), 30);
  return (
    <tr className={listStyles.row} data-open={open || undefined} onClick={onSelect}>
      <th scope="row">
        <div className={listStyles.stack}>
          <Link
            to={`${basePath}/${plan.id}`}
            className={listStyles.primary}
            aria-current={open ? "page" : undefined}
            onClick={(event) => event.stopPropagation()}
          >
            {plan.amc_no}
          </Link>
          <span className={listStyles.sub}>{plan.customer.name}</span>
        </div>
      </th>
      <td>
        {first ? (
          <div className={listStyles.stack}>
            <span>{first.name}</span>
            {more.length > 0 && (
              <span className={listStyles.sub}>and {String(more.length)} more</span>
            )}
          </div>
        ) : (
          "—"
        )}
      </td>
      <td>{plan.plan_type.name}</td>
      <td>
        <div className={listStyles.stack}>
          <span className={styles.nowrap}>
            {formatDate(plan.start_date)} – {formatDate(plan.end_date)}
          </span>
          <span className={`${listStyles.sub} ${endingSoon ? styles.overdue : ""}`}>
            {tenureLabel(plan.tenure_months)}
            {endingSoon ? " · ending soon" : ""}
          </span>
        </div>
      </td>
      <td>
        <span className={styles.status} data-status={plan.state}>
          {AMC_STATE_LABEL[plan.state]}
        </span>
      </td>
      <td className={listStyles.actions} onClick={(event) => event.stopPropagation()}>
        {menu}
      </td>
    </tr>
  );
}

/** Case-insensitive, across number, customer, assets and their serial numbers. */
function matches(plan: AmcPlan, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [
    plan.amc_no,
    plan.customer.name,
    ...plan.assets.flatMap((asset) => [asset.name, asset.serial_number]),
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
