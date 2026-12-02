/**
 * SERVICES -> REQUESTS (the owner, 2026-12-01): every request you may see,
 * newest first, in the shared list format -- a filter on the left (Open by
 * default) and New Request on the right, the topbar's search, a ⋮ per row with
 * Edit, the status moves and Delete, and a request opening beside the list at
 * its own address (`requests/<id>`, `RequestPanel`). New Request and Edit are
 * their own page.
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
import type { ServiceRequest } from "./api/requests";
import { useDeleteRequest, useRequests, useSetRequestStatus } from "./hooks/useRequests";
import { RequestPanel } from "./RequestPanel";
import { CancelRequestDialog } from "./CancelRequestDialog";
import {
  PRIORITY_LABEL,
  REQUEST_MOVES,
  REQUEST_STATUS_LABEL,
  isOpen,
} from "./requestWords";
import { requestFormPath, requestsPath } from "./requestFormPath";
import { useConvertRequest } from "../work-orders/hooks/useWorkOrders";
import { workOrdersPath } from "../work-orders/workOrderWords";
import styles from "./Requests.module.css";

type Filter = "open" | "all" | "NEW" | "IN_PROGRESS" | "COMPLETED" | "CANCELLED" | "overdue";

const FILTERS = [
  { value: "open", label: "Open requests" },
  { value: "all", label: "All requests" },
  { value: "NEW", label: "New" },
  { value: "IN_PROGRESS", label: "In Progress" },
  { value: "overdue", label: "Overdue" },
  { value: "COMPLETED", label: "Completed" },
  { value: "CANCELLED", label: "Cancelled" },
] as const;

const FILTER_WORD: Record<Filter, string> = {
  open: "open requests",
  all: "requests",
  NEW: "new requests",
  IN_PROGRESS: "requests in progress",
  COMPLETED: "completed requests",
  CANCELLED: "cancelled requests",
  overdue: "overdue requests",
};

function keeps(req: ServiceRequest, filter: Filter): boolean {
  if (filter === "open") return isOpen(req.status);
  if (filter === "overdue") return req.is_overdue;
  if (filter === "all") return true;
  return req.status === filter;
}

export function RequestsScreen() {
  const { membership } = useShellContext();
  const access = useAccess();
  const canCreate = access.can("dms.request.create");
  const canUpdate = access.can("dms.request.update");
  const canDelete = access.can("dms.request.delete");
  const canCancel = access.can("dms.request.cancel");
  // CONVERT TO WORK ORDER (2026-12-02) is the work order's create.
  const canConvert = access.can("dms.work_order.create");
  const convert = useConvertRequest();

  const { data: requests, isPending, isError, error, refetch } = useRequests();
  // The TOPBAR's box searches this page ("Search requests", `NavItem.search`).
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useState<Filter>("open");
  const [cancelling, setCancelling] = useState<ServiceRequest | null>(null);
  const [deleting, setDeleting] = useState<ServiceRequest | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const move = useSetRequestStatus();
  const remove = useDeleteRequest();

  const { requestId } = useParams<{ requestId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = requestsPath(membership.org_slug);
  const openForm = (id?: string) =>
    void navigate(requestFormPath({ orgSlug: membership.org_slug, requestId: id, back: pathname }));

  const shown = requests?.filter((req) => keeps(req, filter) && matches(req, query));
  const selected = requestId ? requests?.find((req) => req.id === requestId) : undefined;

  const moveTo = (req: ServiceRequest, to: ServiceRequest["status"]) => {
    if (to === "CANCELLED") {
      setCancelling(req);
      return;
    }
    move.mutate(
      { requestId: req.id, status: to },
      { onError: (err) => setFailure(apiErrorMessage(err, "The request was not changed.")) },
    );
  };

  const confirmDelete = () => {
    if (!deleting) return;
    const gone = deleting;
    remove.mutate(gone.id, {
      onSuccess: () => {
        setDeleting(null);
        if (gone.id === requestId) void navigate(basePath);
      },
      onError: (err) => {
        setDeleting(null);
        setFailure(apiErrorMessage(err, "The request was not deleted."));
      },
    });
  };

  const convertToWorkOrder = (req: ServiceRequest) =>
    convert.mutate(req.id, {
      // The new work order opens on Work Orders.
      onSuccess: (made) => void navigate(`${workOrdersPath(membership.org_slug)}/${made.id}`),
      onError: (err) => setFailure(apiErrorMessage(err, "The request was not converted.")),
    });

  /** The ⋮ of a row, and of the open request's panel. */
  const menu = (req: ServiceRequest) => (
    <RowMenu
      label={`More actions for ${req.request_no}`}
      items={[
        {
          label: "Edit",
          disabled: !canUpdate || !isOpen(req.status),
          onSelect: () => openForm(req.id),
        },
        req.work_order
          ? {
              label: `Open work order ${req.work_order.wo_no}`,
              onSelect: () =>
                void navigate(
                  `${workOrdersPath(membership.org_slug)}/${req.work_order?.id ?? ""}`,
                ),
            }
          : {
              label: "Convert to work order",
              disabled: !canConvert || !isOpen(req.status),
              onSelect: () => convertToWorkOrder(req),
            },
        // A request with a live work order FOLLOWS it: no moving it by hand.
        ...REQUEST_MOVES[req.status].map((step) => ({
          label: step.label,
          disabled:
            Boolean(req.work_order) || (step.to === "CANCELLED" ? !canCancel : !canUpdate),
          onSelect: () => moveTo(req, step.to),
        })),
        {
          label: "Delete",
          disabled: !canDelete || req.status !== "NEW",
          onSelect: () => setDeleting(req),
        },
      ]}
      note={
        req.work_order
          ? `It follows work order ${req.work_order.wo_no}: move that instead.`
          : canUpdate || canCancel || canDelete
            ? isOpen(req.status)
              ? undefined
              : "Reopen or restore it to change it."
            : "You can view requests but not change them."
      }
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Requests</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="requests-filter" value={filter} options={FILTERS} onChange={setFilter} />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 request" : `${String(shown.length)} requests`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          aria-disabled={canCreate ? undefined : true}
          title={canCreate ? undefined : "You can view requests but not raise them."}
          onClick={() => {
            if (canCreate) openForm();
          }}
        >
          <PlusIcon />
          New Request
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="requests" columns={[260, 200, 200, 90, 120, 110, 56]} rows={6} />
          )}

          {isError && (
            <ErrorState
              title="Could not load requests"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Service requests. Select one to see its details.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Request</th>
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
                    <RequestRow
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
                  {requests && requests.length === 0
                    ? "No requests yet. Raise one when a customer calls or messages."
                    : query.trim()
                      ? `No ${FILTER_WORD[filter]} match “${query.trim()}”.`
                      : `No ${FILTER_WORD[filter]}.`}
                </p>
              )}
            </div>
          )}

          {requestId && requests && !selected && (
            <p className={listStyles.missing} role="status">
              That request does not exist.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all requests
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <RequestPanel
              key={selected.id}
              serviceRequest={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      <CancelRequestDialog target={cancelling} onClose={() => setCancelling(null)} />

      <ConfirmDialog
        open={deleting !== null}
        title="Delete request?"
        message={
          deleting
            ? `${deleting.request_no} (${deleting.summary}) will be deleted. This cannot be undone.`
            : ""
        }
        confirmLabel={remove.isPending ? "Deleting…" : "Delete"}
        intent="danger"
        onConfirm={confirmDelete}
        onCancel={() => setDeleting(null)}
      />

      <ConfirmDialog
        open={failure !== null}
        title="Request not changed"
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

function RequestRow({
  req,
  basePath,
  isOpen: open,
  onSelect,
  menu,
}: {
  req: ServiceRequest;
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
            {req.request_no}
          </Link>
          <span className={listStyles.sub}>{req.summary}</span>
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
          {REQUEST_STATUS_LABEL[req.status]}
        </span>
      </td>
      <td className={listStyles.actions} onClick={(event) => event.stopPropagation()}>
        {menu}
      </td>
    </tr>
  );
}

/** Case-insensitive, across number, summary, customer, assets and city. */
function matches(req: ServiceRequest, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [
    req.request_no,
    req.summary,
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
