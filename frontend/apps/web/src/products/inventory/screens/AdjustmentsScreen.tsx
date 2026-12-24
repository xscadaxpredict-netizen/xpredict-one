/**
 * Inventory -> Stock -> STOCK ADJUSTMENTS (Step 1, 2026-12-22): damage, loss, found,
 * count differences. A draft moves nothing and can be edited or deleted; Post moves the
 * stock; Edit after that corrects stock by the difference (2026-12-24); Void writes the exact reverse (the adjustment stays on record, marked Void).
 * An adjustment opens beside the list at `stock/adjustments/<id>`.
 */

import { useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { PlusIcon } from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import {
  ConfirmDialog,
  DetailPanel,
  ErrorState,
  ListFilter,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
  recordPanelStyles as panel,
} from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { apiErrorMessage } from "../../../shared/api/errorMessage";
import { usePageSearch } from "../../../stores/pageSearchStore";
import { VoidReasonDialog } from "../../accounts/components/VoidReasonDialog";
import { longDate, rupees } from "../../dms/sales/components/salesWords";
import type { AdjustmentStatus, AdjustmentSummary } from "../api/stock";
import { ADJUSTMENT_STATUS, money, signed } from "../components/stockWords";
import {
  useAdjustment,
  useAdjustments,
  useDeleteAdjustment,
  usePostAdjustment,
  useVoidAdjustment,
} from "../hooks/useStock";
import styles from "../components/Inventory.module.css";

type Filter = "all" | AdjustmentStatus;

const FILTERS = [
  { value: "all", label: "All adjustments" },
  { value: "DRAFT", label: "Drafts" },
  { value: "POSTED", label: "Posted" },
  { value: "VOID", label: "Void" },
] as const;

export function AdjustmentsScreen() {
  const { membership } = useShellContext();
  const { adjustmentId } = useParams<{ adjustmentId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = `/${membership.org_slug}/inventory/stock/adjustments`;
  const { data, isPending, isError, error, refetch } = useAdjustments();
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useState<Filter>("all");
  const [voiding, setVoiding] = useState<AdjustmentSummary | null>(null);
  const [deleting, setDeleting] = useState<AdjustmentSummary | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const post = usePostAdjustment();
  const voidIt = useVoidAdjustment();
  const remove = useDeleteAdjustment();

  const shown = data?.filter(
    (a) => (filter === "all" || a.status === filter) && matches(a, query),
  );
  const selected = adjustmentId ? data?.find((a) => a.id === adjustmentId) : undefined;
  const editPath = (id: string) => `${basePath}/${id}/edit?back=${encodeURIComponent(pathname)}`;

  const menu = (adjustment: AdjustmentSummary) => (
    <RowMenu
      label={`More actions for ${adjustment.adjustment_no}`}
      items={[
        { label: "View details", onSelect: () => void navigate(`${basePath}/${adjustment.id}`) },
        ...(adjustment.status !== "VOID"
          ? [{ label: "Edit", onSelect: () => void navigate(editPath(adjustment.id)) }]
          : []),
        ...(adjustment.status === "DRAFT"
          ? [
              {
                label: "Post",
                onSelect: () =>
                  post.mutate(adjustment.id, {
                    onError: (e) => setFailure(apiErrorMessage(e, "Not posted.")),
                  }),
              },
              { label: "Delete", danger: true, onSelect: () => setDeleting(adjustment) },
            ]
          : []),
        ...(adjustment.status === "POSTED"
          ? [{ label: "Void", danger: true, onSelect: () => setVoiding(adjustment) }]
          : []),
      ]}
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Stock Adjustments</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="adjustment-filter" value={filter} options={FILTERS} onChange={setFilter} />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 adjustment" : `${String(shown.length)} adjustments`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          onClick={() => void navigate(`${basePath}/new?back=${encodeURIComponent(pathname)}`)}
        >
          <PlusIcon />
          New Adjustment
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="adjustments" columns={[160, 110, 160, 80, 110, 90, 56]} rows={5} />
          )}
          {isError && (
            <ErrorState
              title="Could not load adjustments"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Stock adjustments. Select one to see its items.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Adjustment</th>
                    <th scope="col">Date</th>
                    <th scope="col">Reason</th>
                    <th scope="col" className={styles.numeric}>
                      Qty change
                    </th>
                    <th scope="col" className={styles.numeric}>
                      Value change
                    </th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((adjustment) => {
                    const isOpen = adjustment.id === selected?.id;
                    const status = ADJUSTMENT_STATUS[adjustment.status];
                    const qty = adjustment.quantity_change ?? 0;
                    const value = Number(adjustment.value_change ?? 0);
                    return (
                      <tr
                        key={adjustment.id}
                        className={listStyles.row}
                        data-open={isOpen || undefined}
                        onClick={() => void navigate(`${basePath}/${adjustment.id}`)}
                      >
                        <th scope="row">
                          <div className={listStyles.stack}>
                            <Link
                              to={`${basePath}/${adjustment.id}`}
                              className={`${listStyles.primary} ${styles.nowrap}`}
                              aria-current={isOpen ? "page" : undefined}
                              onClick={(event) => event.stopPropagation()}
                            >
                              {adjustment.adjustment_no}
                            </Link>
                            <span className={listStyles.sub}>
                              {adjustment.line_count === 1
                                ? "1 item"
                                : `${String(adjustment.line_count)} items`}
                              {adjustment.reference ? ` · ${adjustment.reference}` : ""}
                            </span>
                          </div>
                        </th>
                        <td className={styles.nowrap}>{longDate(adjustment.adjustment_date)}</td>
                        <td>{adjustment.reason_name}</td>
                        <td className={`${styles.numeric} ${qty >= 0 ? styles.in : styles.out}`}>
                          {signed(qty)}
                        </td>
                        <td className={styles.numeric}>
                          {value >= 0 ? "+" : "−"}
                          {rupees(Math.abs(value))}
                        </td>
                        <td>
                          <span className={styles.badge} data-tone={status.tone}>
                            {status.label}
                          </span>
                        </td>
                        <td
                          className={listStyles.actions}
                          onClick={(event) => event.stopPropagation()}
                        >
                          {menu(adjustment)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {data && data.length === 0
                    ? "No adjustments yet. Use one for damage, loss, found stock or a count difference."
                    : query.trim()
                      ? `No adjustments match “${query.trim()}”.`
                      : "No adjustments here."}
                </p>
              )}
            </div>
          )}

          {adjustmentId && data && !selected && (
            <p className={listStyles.missing} role="status">
              That adjustment no longer exists.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all adjustments
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <AdjustmentPanel
              key={selected.id}
              summary={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      <VoidReasonDialog
        recordNo={voiding?.adjustment_no ?? null}
        noun="adjustment"
        description="The adjustment stays on record with its number, marked Void, and its stock change is reversed."
        pending={voidIt.isPending}
        onVoid={(reason, callbacks) =>
          voiding && voidIt.mutate({ id: voiding.id, reason }, callbacks)
        }
        onClose={() => setVoiding(null)}
      />

      <ConfirmDialog
        open={deleting !== null}
        title="Delete this draft?"
        message={`${deleting?.adjustment_no ?? ""} has not moved any stock. It will be deleted.`}
        confirmLabel="Delete draft"
        intent="danger"
        onConfirm={() => {
          if (deleting)
            remove.mutate(deleting.id, {
              onSuccess: () => {
                if (deleting.id === adjustmentId) void navigate(basePath);
              },
              onError: (e) => setFailure(apiErrorMessage(e, "Not deleted.")),
            });
          setDeleting(null);
        }}
        onCancel={() => setDeleting(null)}
      />

      <ConfirmDialog
        open={failure !== null}
        title="Stock not changed"
        message={failure ?? ""}
        confirmLabel="OK"
        intent="primary"
        onConfirm={() => setFailure(null)}
        onCancel={() => setFailure(null)}
      />
    </div>
  );
}

function AdjustmentPanel({
  summary,
  menu,
  onClose,
}: {
  summary: AdjustmentSummary;
  menu: React.ReactNode;
  onClose: () => void;
}) {
  const { data, isPending } = useAdjustment(summary.id);
  const status = ADJUSTMENT_STATUS[summary.status];
  const total = data?.lines.reduce((sum, line) => sum + Number(line.value), 0) ?? 0;
  return (
    <DetailPanel
      label={summary.adjustment_no}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{summary.adjustment_no}</h2>
            <p className={panel.description}>
              {summary.reason_name} · {longDate(summary.adjustment_date)}
            </p>
          </div>
          {menu}
        </>
      }
    >
      <div className={panel.panel}>
        <div className={panel.scroll}>
          <p>
            <span className={styles.badge} data-tone={status.tone}>
              {status.label}
            </span>
          </p>
          {isPending && <p className={styles.muted}>Loading…</p>}
          {data && (
            <>
              {(data.reference || data.notes || data.void_reason) && (
                <dl className={styles.sectionGap}>
                  {data.reference && (
                    <>
                      <dt className={styles.muted}>Reference</dt>
                      <dd style={{ margin: "2px 0 8px" }}>{data.reference}</dd>
                    </>
                  )}
                  {data.notes && (
                    <>
                      <dt className={styles.muted}>Notes</dt>
                      <dd style={{ margin: "2px 0 8px", whiteSpace: "pre-line" }}>{data.notes}</dd>
                    </>
                  )}
                  {data.void_reason && (
                    <>
                      <dt className={styles.muted}>Why it was voided</dt>
                      <dd style={{ margin: "2px 0 8px" }}>{data.void_reason}</dd>
                    </>
                  )}
                </dl>
              )}
              <table className={`${styles.miniTable} ${styles.sectionGap}`}>
                <thead>
                  <tr>
                    <th scope="col">Item</th>
                    <th scope="col" className={styles.numeric}>
                      Change
                    </th>
                    <th scope="col" className={styles.numeric}>
                      Cost
                    </th>
                    <th scope="col" className={styles.numeric}>
                      Value
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {data.lines.map((line) => (
                    <tr key={line.id}>
                      <td>
                        {line.item_name}
                        {line.item_code && <div className={styles.muted}>{line.item_code}</div>}
                      </td>
                      <td
                        className={`${styles.numeric} ${line.quantity >= 0 ? styles.in : styles.out}`}
                      >
                        {signed(line.quantity)} {line.unit}
                      </td>
                      <td className={styles.numeric}>{rupees(line.rate)}</td>
                      <td className={styles.numeric}>{money(line.value)}</td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr>
                    <td>Total</td>
                    <td className={styles.numeric}>{signed(summary.quantity_change ?? 0)}</td>
                    <td />
                    <td className={styles.numeric}>{money(total)}</td>
                  </tr>
                </tfoot>
              </table>
              <p className={`${styles.muted} ${styles.sectionGap}`}>
                {summary.status === "DRAFT"
                  ? "A draft has not moved any stock. Post it to change stock."
                  : "Valued at each item's cost price."}
                {data.edited_at &&
                  ` Edited on ${longDate(data.edited_at.slice(0, 10))}; the Stock Ledger shows what changed.`}
              </p>
            </>
          )}
        </div>
      </div>
    </DetailPanel>
  );
}

function matches(adjustment: AdjustmentSummary, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [adjustment.adjustment_no, adjustment.reason_name, adjustment.reference]
    .join(" ")
    .toLowerCase()
    .includes(needle);
}
