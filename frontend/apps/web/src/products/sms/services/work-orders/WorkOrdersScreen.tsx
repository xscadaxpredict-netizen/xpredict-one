/**
 * SERVICES -> WORK ORDERS (the owner, 2026-12-02): every work order you may
 * see, newest first, in the shared list format -- a filter on the left (Open
 * by default) and New Work Order on the right, the topbar's search, a ⋮ per row
 * with Edit, the status moves and Delete, and a work order opening beside the
 * list at its own address (`work-orders/<id>`, `WorkOrderPanel`). New Work
 * Order and Edit are their own page. One made from a request says so.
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
import type { WorkOrder } from "./api/workOrders";
import { useDeleteWorkOrder, useWorkOrders, useSetWorkOrderStatus } from "./hooks/useWorkOrders";
import { WorkOrderPanel } from "./WorkOrderPanel";
import { CancelWorkOrderDialog } from "./CancelWorkOrderDialog";
import { PRIORITY_LABEL } from "../requests/requestWords";
import {
  WORK_ORDER_BY_VISIT,
  WORK_ORDER_MOVES,
  WORK_ORDER_STATUS_LABEL,
  isOpenWorkOrder,
  workOrderFormPath,
  workOrdersPath,
} from "./workOrderWords";
import styles from "../requests/Requests.module.css";

type Filter = "open" | "all" | "NEW" | "IN_PROGRESS" | "COMPLETED" | "CANCELLED" | "overdue";

const FILTERS = [
  { value: "open", label: "Open work orders" },
  { value: "all", label: "All work orders" },
  { value: "NEW", label: "New" },
  { value: "IN_PROGRESS", label: "In Progress" },
  { value: "overdue", label: "Overdue" },
  { value: "COMPLETED", label: "Completed" },
  { value: "CANCELLED", label: "Cancelled" },
] as const;

const FILTER_WORD: Record<Filter, string> = {
  open: "open work orders",
  all: "work orders",
  NEW: "new work orders",
  IN_PROGRESS: "work orders in progress",
  COMPLETED: "completed work orders",
  CANCELLED: "cancelled work orders",
  overdue: "overdue work orders",
};

function keeps(req: WorkOrder, filter: Filter): boolean {
  if (filter === "open") return isOpenWorkOrder(req.status);
  if (filter === "overdue") return req.is_overdue;
  if (filter === "all") return true;
  return req.status === filter;
}

export function WorkOrdersScreen() {
  const { membership } = useShellContext();
  const access = useAccess();
  const canCreate = access.can("sms.work_order.create");
  const canUpdate = access.can("sms.work_order.update");
  const canDelete = access.can("sms.work_order.delete");
  const canCancel = access.can("sms.work_order.cancel");

  const { data: workOrders, isPending, isError, error, refetch } = useWorkOrders();
  // The TOPBAR's box searches this page ("Search work orders", `NavItem.search`).
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useListFilter<Filter>(FILTERS, "open");
  const [cancelling, setCancelling] = useState<WorkOrder | null>(null);
  const [deleting, setDeleting] = useState<WorkOrder | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const move = useSetWorkOrderStatus();
  const remove = useDeleteWorkOrder();

  const { workOrderId } = useParams<{ workOrderId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = workOrdersPath(membership.org_slug);
  const openForm = (id?: string) =>
    void navigate(workOrderFormPath({ orgSlug: membership.org_slug, workOrderId: id, back: pathname }));

  const shown = workOrders?.filter((req) => keeps(req, filter) && matches(req, query));
  const selected = workOrderId ? workOrders?.find((req) => req.id === workOrderId) : undefined;

  const moveTo = (req: WorkOrder, to: WorkOrder["status"]) => {
    if (to === "CANCELLED") {
      setCancelling(req);
      return;
    }
    move.mutate(
      { workOrderId: req.id, status: to },
      { onError: (err) => setFailure(apiErrorMessage(err, "The work order was not changed.")) },
    );
  };

  const confirmDelete = () => {
    if (!deleting) return;
    const gone = deleting;
    remove.mutate(gone.id, {
      onSuccess: () => {
        setDeleting(null);
        if (gone.id === workOrderId) void navigate(basePath);
      },
      onError: (err) => {
        setDeleting(null);
        setFailure(apiErrorMessage(err, "The work order was not deleted."));
      },
    });
  };

  /** The ⋮ of a row, and of the open work order's panel. */
  const menu = (req: WorkOrder) => (
    <RowMenu
      label={`More actions for ${req.wo_no}`}
      items={[
        {
          label: "Edit",
          disabled: req.only_by_visit || !canUpdate || !isOpenWorkOrder(req.status),
          onSelect: () => openForm(req.id),
        },
        ...WORK_ORDER_MOVES[req.status].map((step) => ({
          label: step.label,
          disabled:
            req.only_by_visit ||
            (step.to === "CANCELLED"
              ? !canCancel
              : // A New one with services finishes through its appointments.
                !canUpdate || (req.status === "NEW" && hasServices(req))),
          onSelect: () => moveTo(req, step.to),
        })),
        {
          label: "Delete",
          disabled: req.only_by_visit || !canDelete || req.status !== "NEW",
          onSelect: () => setDeleting(req),
        },
      ]}
      note={
        !(canUpdate || canCancel || canDelete)
          ? "You can view work orders but not change them."
          : req.only_by_visit
            ? WORK_ORDER_BY_VISIT
            : isOpenWorkOrder(req.status)
              ? undefined
              : "Reopen or restore it to change it."
      }
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Work Orders</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="work-orders-filter" value={filter} options={FILTERS} onChange={setFilter} />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 work order" : `${String(shown.length)} work orders`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          title={canCreate ? undefined : "You can view work orders but not make them."}
          onClick={() => {
            if (canCreate) openForm();
          }}
        >
          <PlusIcon />
          New Work Order
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="work orders" columns={[260, 200, 200, 90, 120, 110, 56]} rows={6} />
          )}

          {isError && (
            <ErrorState
              title="Could not load work orders"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Work orders. Select one to see its details.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Work order</th>
                    <th scope="col">Company / Contact</th>
                    <th scope="col">Assets</th>
                    <th scope="col">Priority</th>
                    <th scope="col">Due</th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((req) => (
                    <WorkOrderRow
                      key={req.id}
                      req={req}
                      basePath={basePath}
                      isOpen={req.id === selected?.id}
                      onSelect={() => void navigate(`${basePath}/${req.id}`)}
                      menu={menu(req)}
                    />
                  ))}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {workOrders && workOrders.length === 0
                    ? "No work orders yet. Convert a request, or make one directly."
                    : query.trim()
                      ? `No ${FILTER_WORD[filter]} match “${query.trim()}”.`
                      : `No ${FILTER_WORD[filter]}.`}
                </p>
              )}
            </div>
          )}

          {workOrderId && workOrders && !selected && (
            <p className={listStyles.missing} role="status">
              That work order does not exist.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all work orders
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <WorkOrderPanel
              key={selected.id}
              workOrder={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      <CancelWorkOrderDialog target={cancelling} onClose={() => setCancelling(null)} />

      <ConfirmDialog
        open={deleting !== null}
        title="Delete work order?"
        message={
          deleting
            ? `${deleting.wo_no} (${deleting.summary}) will be deleted. This cannot be undone.`
            : ""
        }
        confirmLabel={remove.isPending ? "Deleting…" : "Delete"}
        intent="danger"
        onConfirm={confirmDelete}
        onCancel={() => setDeleting(null)}
      />

      <ConfirmDialog
        open={failure !== null}
        title="Work order not changed"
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

function WorkOrderRow({
  req,
  basePath,
  isOpen: open,
  onSelect,
  menu,
}: {
  req: WorkOrder;
  basePath: string;
  isOpen: boolean;
  onSelect: () => void;
  menu: ReactNode;
}) {
  const [firstAsset, ...moreAssets] = req.assets;
  return (
    <tr className={listStyles.row} data-open={open || undefined} onClick={onSelect}>
      <th scope="row">
        <div className={listStyles.stack}>
          <Link
            to={`${basePath}/${req.id}`}
            className={listStyles.primary}
            aria-current={open ? "page" : undefined}
            onClick={(event) => event.stopPropagation()}
          >
            {req.wo_no}
          </Link>
          <span className={listStyles.sub}>
            {req.summary}
            {req.request ? ` · from ${req.request.request_no}` : ""}
          </span>
        </div>
      </th>
      <td>
        <div className={listStyles.stack}>
          <span>{req.party_name}</span>
          {req.customer && req.contact && (
            <span className={listStyles.sub}>{req.contact.name}</span>
          )}
        </div>
      </td>
      <td>
        {firstAsset ? (
          <div className={listStyles.stack}>
            <span>{firstAsset.name}</span>
            <span className={listStyles.sub}>
              {moreAssets.length
                ? `and ${String(moreAssets.length)} more`
                : firstAsset.serial_number || firstAsset.item_name}
            </span>
          </div>
        ) : (
          "—"
        )}
      </td>
      <td>
        <span className={styles.priority} data-priority={req.priority}>
          {PRIORITY_LABEL[req.priority]}
        </span>
      </td>
      <td>
        {req.due_date ? (
          <div className={listStyles.stack}>
            <span className={styles.nowrap}>{formatDate(req.due_date)}</span>
            {req.is_overdue && <span className={`${listStyles.sub} ${styles.overdue}`}>Overdue</span>}
          </div>
        ) : (
          "—"
        )}
      </td>
      <td>
        <span className={styles.status} data-status={req.status}>
          {WORK_ORDER_STATUS_LABEL[req.status]}
        </span>
      </td>
      <td className={listStyles.actions} onClick={(event) => event.stopPropagation()}>
        {menu}
      </td>
    </tr>
  );
}

const hasServices = (req: WorkOrder) => req.items.some((line) => line.line_type === "SERVICE");

/** Case-insensitive, across number, summary, customer, assets and city. */
function matches(req: WorkOrder, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [
    req.wo_no,
    req.summary,
    req.request?.request_no,
    req.customer?.name,
    req.contact?.name,
    req.address.city,
    ...req.assets.flatMap((a) => [a.name, a.serial_number]),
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
