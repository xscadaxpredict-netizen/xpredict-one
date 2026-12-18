/**
 * Accounts -> Payables -> EXPENSES (the owner, 2026-12-15): money already spent
 * with no bill to pay later -- fuel, travel, couriers, site costs. Filter by
 * head or status; an expense opens beside the list at `payables/expenses/<id>`.
 * Recorded once and final; its one action after that is Void.
 */

import { useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { PlusIcon } from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import {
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
import { longDate, rupees } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/screens/Sales.module.css";
import type { Expense, ExpenseCategory } from "../api/types";
import { ExpensePanel, ExpenseStatusBadge } from "../components/ExpensePanel";
import { EXPENSE_CATEGORY_LABEL } from "../components/payablesWords";
import { VoidReasonDialog } from "../components/VoidReasonDialog";
import { useExpenses, useVoidExpense } from "../hooks/useAccounts";

type Filter = "all" | "RECORDED" | "VOID" | ExpenseCategory;

const FILTERS: { value: Filter; label: string }[] = [
  { value: "all", label: "All expenses" },
  { value: "RECORDED", label: "Recorded" },
  { value: "VOID", label: "Void" },
  ...(Object.keys(EXPENSE_CATEGORY_LABEL) as ExpenseCategory[]).map((c) => ({
    value: c,
    label: EXPENSE_CATEGORY_LABEL[c],
  })),
];

function inFilter(expense: Expense, filter: Filter): boolean {
  if (filter === "all") return true;
  if (filter === "RECORDED" || filter === "VOID") return expense.status === filter;
  return expense.category === filter;
}

export function ExpensesScreen() {
  const { membership } = useShellContext();
  const { data: expenses, isPending, isError, error, refetch } = useExpenses();
  const voidIt = useVoidExpense();
  const query = usePageSearch((state) => state.query);
  const [filter, setFilter] = useState<Filter>("all");

  const { expenseId } = useParams<{ expenseId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = `/${membership.org_slug}/accounts/payables/expenses`;
  const [voiding, setVoiding] = useState<Expense | null>(null);

  const period = usePeriodFilter();
  const companies = companyOptions(expenses, (r) => ({ id: r.vendor_id, name: r.paid_to }));
  const shown = expenses?.filter(
    (e) =>
      inFilter(e, filter) &&
      matches(e, query) &&
      period.matches(e.expense_date, e.vendor_id, e.paid_to),
  );
  const selected = expenseId ? expenses?.find((e) => e.id === expenseId) : undefined;
  const recordedTotal = shown
    ?.filter((e) => e.status === "RECORDED")
    .reduce((sum, e) => sum + Number(e.total), 0);

  const menu = (expense: Expense) => (
    <RowMenu
      label={`More actions for ${expense.expense_no}`}
      items={[
        { label: "View details", onSelect: () => void navigate(`${basePath}/${expense.id}`) },
        ...(expense.status === "RECORDED"
          ? [{ label: "Void", danger: true, onSelect: () => setVoiding(expense) }]
          : []),
      ]}
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Expenses</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="expenses-filter" value={filter} options={FILTERS} onChange={setFilter} />
        <PeriodFilter
          id="expenses-period"
          state={period.state}
          onChange={period.setState}
          companies={companies}
          companyLabel="vendor"
        />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 expense" : `${String(shown.length)} expenses`}
            {recordedTotal ? ` · ${rupees(recordedTotal)} spent` : ""}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          onClick={() => void navigate(`${basePath}/new?back=${encodeURIComponent(pathname)}`)}
        >
          <PlusIcon />
          New Expense
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="expenses" columns={[200, 220, 120, 110, 110, 56]} rows={5} />
          )}

          {isError && (
            <ErrorState
              title="Could not load expenses"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Every expense. Select one to see its details.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Expense</th>
                    <th scope="col">Paid to</th>
                    <th scope="col" className={styles.numericHead}>
                      Total
                    </th>
                    <th scope="col">Date</th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((expense) => {
                    const isOpen = expense.id === selected?.id;
                    return (
                      <tr
                        key={expense.id}
                        className={listStyles.row}
                        data-open={isOpen || undefined}
                        onClick={() => void navigate(`${basePath}/${expense.id}`)}
                      >
                        <th scope="row">
                          <div className={listStyles.stack}>
                            <Link
                              to={`${basePath}/${expense.id}`}
                              className={`${listStyles.primary} ${styles.nowrap}`}
                              aria-current={isOpen ? "page" : undefined}
                              onClick={(event) => event.stopPropagation()}
                            >
                              {expense.expense_no}
                            </Link>
                            <span className={`${listStyles.sub} ${styles.nowrap}`}>
                              {EXPENSE_CATEGORY_LABEL[expense.category]}
                            </span>
                          </div>
                        </th>
                        <td>
                          <div className={listStyles.stack}>
                            <span>{expense.paid_to || "—"}</span>
                            {expense.reference_no && (
                              <span className={`${listStyles.sub} ${styles.nowrap}`}>
                                # {expense.reference_no}
                              </span>
                            )}
                          </div>
                        </td>
                        <td className={styles.numericCell}>
                          <span className={styles.amount}>{rupees(expense.total)}</span>
                        </td>
                        <td className={styles.nowrap}>{longDate(expense.expense_date)}</td>
                        <td>
                          <ExpenseStatusBadge expense={expense} />
                        </td>
                        <td
                          className={listStyles.actions}
                          onClick={(event) => event.stopPropagation()}
                        >
                          {menu(expense)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {expenses && expenses.length === 0
                    ? "No expenses yet. Record one with New Expense."
                    : query.trim()
                      ? `No expenses match “${query.trim()}”.`
                      : "No expenses."}
                </p>
              )}
            </div>
          )}

          {expenseId && expenses && !selected && (
            <p className={listStyles.missing} role="status">
              That expense no longer exists.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all expenses
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <ExpensePanel
              key={selected.id}
              expense={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      <VoidReasonDialog
        recordNo={voiding?.expense_no ?? null}
        noun="expense"
        description="The expense stays on record with its number, marked Void, and stops counting."
        pending={voidIt.isPending}
        onVoid={(reason, callbacks) =>
          voiding && voidIt.mutate({ expenseId: voiding.id, reason }, callbacks)
        }
        onClose={() => setVoiding(null)}
      />
    </div>
  );
}

function matches(expense: Expense, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [
    expense.expense_no,
    expense.paid_to,
    expense.reference_no,
    EXPENSE_CATEGORY_LABEL[expense.category],
    expense.notes,
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase()
    .includes(needle);
}
