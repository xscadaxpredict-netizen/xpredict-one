import { useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { PlusIcon } from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import {
  ConfirmDialog,
  ErrorState,
  ListFilter,
  RowMenu,
  TableSkeleton,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import {
  PeriodFilter,
  companyOptions,
  usePeriodFilter,
} from "../../../shared/components/PeriodFilter";
import { usePageSearch } from "../../../stores/pageSearchStore";
import { longDate } from "../../dms/sales/components/salesWords";
import { apiErrorMessage } from "../../../shared/api/errorMessage";
import styles from "../../dms/sales/screens/Sales.module.css";
import type { SalesReturn, SalesReturnStatus } from "../api/types";
import { SalesReturnPanel, SalesReturnStatusBadge } from "../components/SalesReturnPanel";
import {
  useCancelSalesReturn,
  useDeleteSalesReturn,
  useReceiveSalesReturn,
  useSalesReturns,
} from "../hooks/useAccounts";

type Filter = "all" | SalesReturnStatus;

const FILTERS = [
  { value: "all", label: "All returns" },
  { value: "DRAFT", label: "Draft" },
  { value: "RECEIVED", label: "Received" },
  { value: "CANCELLED", label: "Cancelled" },
] as const;

export function SalesReturnsScreen() {
  const { membership } = useShellContext();
  const { data: returns, isPending, isError, error, refetch } = useSalesReturns();
  const receive = useReceiveSalesReturn();
  const cancel = useCancelSalesReturn();
  const remove = useDeleteSalesReturn();

  const [filter, setFilter] = useState<Filter>("all");
  const [confirming, setConfirming] = useState<{
    mode: "receive" | "cancel" | "delete";
    item: SalesReturn;
  } | null>(
    null,
  );
  const [actionError, setActionError] = useState("");
  const query = usePageSearch((state) => state.query);
  const { returnId } = useParams<{ returnId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();

  const basePath = `/${membership.org_slug}/accounts/sales/returns`;
  const creditNotesPath = `/${membership.org_slug}/accounts/sales/credit-notes`;

  const needle = query.trim().toLowerCase();
  const period = usePeriodFilter();
  const companies = companyOptions(returns, (r) => ({ id: r.customer_id, name: r.customer_name }));
  const shown = returns?.filter((sr) => {
    if (filter !== "all" && sr.status !== filter) return false;
    if (!period.matches(sr.return_date, sr.customer_id, sr.customer_name)) return false;
    if (!needle) return true;
    return [sr.return_no, sr.customer_name, sr.invoice_no, sr.order_no, sr.reason]
      .join(" ")
      .toLowerCase()
      .includes(needle);
  });
  const selected = returnId ? returns?.find((sr) => sr.id === returnId) : undefined;

  const menu = (sr: SalesReturn) => (
    <RowMenu
      label={`More actions for ${sr.return_no}`}
      items={[
        // Always something to open (2026-12-16): a cancelled return had none.
        { label: "View details", onSelect: () => void navigate(`${basePath}/${sr.id}`) },
        ...(sr.status === "DRAFT"
          ? [
              {
                label: "Edit",
                onSelect: () =>
                  void navigate(`${basePath}/${sr.id}/edit?back=${encodeURIComponent(pathname)}`),
              },
              {
                label: "Mark received",
                onSelect: () => setConfirming({ mode: "receive", item: sr }),
              },
              {
                label: "Cancel",
                danger: true,
                onSelect: () => setConfirming({ mode: "cancel", item: sr }),
              },
              ...(sr.credit_note_count === 0
                ? [
                    {
                      label: "Delete",
                      danger: true,
                      onSelect: () => setConfirming({ mode: "delete", item: sr }),
                    },
                  ]
                : []),
            ]
          : []),
        // Its credit note is raised when the goods are received (2026-12-15);
        // one is made by hand only if that one was voided.
        ...(sr.credit_note
          ? [
              {
                label: "View credit note",
                onSelect: () => void navigate(`${creditNotesPath}/${sr.credit_note!.id}`),
              },
            ]
          : sr.status === "RECEIVED"
            ? [
                {
                  label: "Create credit note",
                  onSelect: () =>
                    void navigate(
                      `${creditNotesPath}/new?sales_return=${sr.id}&back=${encodeURIComponent(pathname)}`,
                    ),
                },
              ]
            : []),
      ]}
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Sales Returns</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="sales-returns-filter" value={filter} options={FILTERS} onChange={setFilter} />
        <PeriodFilter
          id="sales-returns-period"
          state={period.state}
          onChange={period.setState}
          companies={companies}
        />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 return" : `${String(shown.length)} returns`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          onClick={() => void navigate(`${basePath}/new?back=${encodeURIComponent(pathname)}`)}
        >
          <PlusIcon />
          New Sales Return
        </button>
      </div>

      {actionError && (
        <p className={styles.bannerError} role="alert">
          {actionError}
        </p>
      )}

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="sales returns" columns={[140, 200, 140, 110, 110, 56]} rows={5} />
          )}

          {isError && (
            <ErrorState
              title="Could not load sales returns"
              code={asProblem(error).code}
              onRetry={() => void refetch()}
            />
          )}

          {shown && shown.length === 0 && (
            <p className={listStyles.empty}>
              {returns?.length === 0
                ? "No sales returns yet."
                : "No sales returns match the current filter."}
            </p>
          )}

          {shown && shown.length > 0 && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Every sales return. Select one to see its details and items.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Return</th>
                    <th scope="col">Customer</th>
                    <th scope="col">Date</th>
                    <th scope="col" className={styles.numericHead}>
                      Items
                    </th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((sr) => {
                    const totalQty = sr.items.reduce((acc, item) => acc + item.quantity, 0);
                    const isOpen = sr.id === selected?.id;
                    return (
                      <tr
                        key={sr.id}
                        className={listStyles.row}
                        data-open={isOpen || undefined}
                        onClick={() => void navigate(`${basePath}/${sr.id}`)}
                      >
                        <th scope="row">
                          <div className={listStyles.stack}>
                            <Link
                              to={`${basePath}/${sr.id}`}
                              className={`${listStyles.primary} ${styles.nowrap}`}
                              aria-current={isOpen ? "page" : undefined}
                              onClick={(e) => e.stopPropagation()}
                            >
                              {sr.return_no}
                            </Link>
                            <span className={`${listStyles.sub} ${styles.nowrap}`}>
                              {sr.invoice_no || sr.order_no || "Standalone"}
                            </span>
                          </div>
                        </th>
                        <td>{sr.customer_name}</td>
                        <td className={styles.nowrap}>{longDate(sr.return_date)}</td>
                        <td className={styles.numericCell}>{String(totalQty)}</td>
                        <td>
                          <SalesReturnStatusBadge salesReturn={sr} />
                        </td>
                        <td className={listStyles.actions} onClick={(e) => e.stopPropagation()}>
                          {menu(sr)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {returnId && !isPending && returns && !selected && (
            <p className={listStyles.missing} role="status">
              That sales return does not exist.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to sales returns
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <SalesReturnPanel
            salesReturn={selected}
            menu={menu(selected)}
            onClose={() => void navigate(basePath)}
          />
        )}
      </div>

      {confirming && (
        <ConfirmDialog
          open
          title={
            confirming.mode === "receive"
              ? `Mark ${confirming.item.return_no} received?`
              : confirming.mode === "delete"
                ? `Delete ${confirming.item.return_no}?`
                : `Cancel ${confirming.item.return_no}?`
          }
          message={
            confirming.mode === "receive"
              ? confirming.item.invoice_id
                ? `A credit note is raised for the returned goods at ${confirming.item.invoice_no}'s rates and tax, and ${confirming.item.invoice_no} is tagged as returned. If the invoice still has something due, the credit is taken off it; if it is already paid, the credit note stays open for you to refund.`
                : "A credit note is raised for the returned goods. It stays open for you to refund or apply to an invoice."
              : confirming.mode === "delete"
                ? "This draft sales return will be permanently removed."
                : "This draft sales return will be marked cancelled."
          }
          confirmLabel={
            confirming.mode === "receive"
              ? "Mark received"
              : confirming.mode === "delete"
                ? "Delete"
                : "Cancel return"
          }
          intent={confirming.mode === "receive" ? "primary" : "danger"}
          onCancel={() => setConfirming(null)}
          onConfirm={() => {
            setActionError("");
            const target = confirming.item;
            if (confirming.mode === "receive") {
              receive.mutate(target.id, {
                onSuccess: () => setConfirming(null),
                onError: (err) => {
                  setConfirming(null);
                  setActionError(apiErrorMessage(err, "Could not mark received."));
                },
              });
            } else if (confirming.mode === "delete") {
              remove.mutate(target.id, {
                onSuccess: () => {
                  setConfirming(null);
                  if (target.id === selected?.id) void navigate(basePath);
                },
                onError: (err) => {
                  setConfirming(null);
                  setActionError(apiErrorMessage(err, "Could not delete sales return."));
                },
              });
            } else {
              cancel.mutate(target.id, {
                onSuccess: () => setConfirming(null),
                onError: (err) => {
                  setConfirming(null);
                  setActionError(apiErrorMessage(err, "Could not cancel sales return."));
                },
              });
            }
          }}
        />
      )}
    </div>
  );
}
