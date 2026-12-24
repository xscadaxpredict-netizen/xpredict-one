/**
 * Accounts -> Payables -> BILLS (the owner, 2026-12-15): every vendor's bill, in
 * the Invoices list's format -- a status filter, a ⋮ per row, and a bill opening
 * beside the list at its own address (`payables/bills/<id>`).
 *
 * NO DRAFTS: a bill is made on New Bill -- from a sent purchase order (Purchase
 * Orders -> Create bill) or standalone -- and saved numbered and final. After
 * that: Record payment (Payments Made) while anything is due, and Void while
 * nothing is paid. No due dates.
 */

import { useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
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
import { DueTag } from "../components/dueWords";
import {
  PeriodFilter,
  companyOptions,
  usePeriodFilter,
} from "../../../shared/components/PeriodFilter";
import { usePageSearch } from "../../../stores/pageSearchStore";
import { longDate, rupees } from "../../dms/sales/components/salesWords";
import styles from "../../dms/sales/screens/Sales.module.css";
import type { Bill } from "../api/types";
import { BillDocument } from "../components/BillDocument";
import { BillPanel, BillStatusBadge } from "../components/BillPanel";
import { VoidBillDialog } from "../components/VoidBillDialog";
import { useBills } from "../hooks/useAccounts";

type Filter = "all" | Bill["status"] | "ORDER" | "STANDALONE";

const FILTERS = [
  { value: "all", label: "All bills" },
  { value: "OPEN", label: "Open" },
  { value: "PARTIALLY_PAID", label: "Partially paid" },
  { value: "PAID", label: "Paid" },
  { value: "VOID", label: "Void" },
  { value: "ORDER", label: "From a purchase order" },
  { value: "STANDALONE", label: "Standalone" },
] as const;

const FILTER_WORD: Record<Filter, string> = {
  all: "",
  OPEN: "open ",
  PARTIALLY_PAID: "partially paid ",
  PAID: "paid ",
  VOID: "void ",
  ORDER: "purchase-order ",
  STANDALONE: "standalone ",
};

function readFilter(value: string | null): Filter {
  return FILTERS.find((f) => f.value === value)?.value ?? "all";
}

function inFilter(bill: Bill, filter: Filter): boolean {
  switch (filter) {
    case "all":
      return true;
    case "ORDER":
      return bill.purchase_order_id !== null;
    case "STANDALONE":
      return bill.purchase_order_id === null;
    default:
      return bill.status === filter;
  }
}

export function BillsScreen() {
  const { membership } = useShellContext();
  const { data: bills, isPending, isError, error, refetch } = useBills();
  const query = usePageSearch((state) => state.query);
  const [search] = useSearchParams();
  const [filter, setFilter] = useState<Filter>(readFilter(search.get("status")));

  const { billId } = useParams<{ billId: string }>();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const basePath = `/${membership.org_slug}/accounts/payables/bills`;

  const [viewing, setViewing] = useState<Bill | null>(null);
  const [voiding, setVoiding] = useState<Bill | null>(null);

  const period = usePeriodFilter();
  const companies = companyOptions(bills, (r) => ({ id: r.vendor_id, name: r.vendor_name }));
  const shown = bills?.filter(
    (bill) =>
      inFilter(bill, filter) &&
      matches(bill, query) &&
      period.matches(bill.bill_date, bill.vendor_id, bill.vendor_name),
  );
  const selected = billId ? bills?.find((bill) => bill.id === billId) : undefined;

  const menu = (bill: Bill) => (
    <RowMenu
      label={`More actions for ${bill.bill_no}`}
      items={[
        { label: "View / print", onSelect: () => setViewing(bill) },
        ...(bill.status === "OPEN" || bill.status === "PARTIALLY_PAID"
          ? [
              {
                label: "Record payment",
                onSelect: () =>
                  void navigate(
                    `/${membership.org_slug}/accounts/payables/payments/new?bill=${bill.id}&back=${encodeURIComponent(pathname)}`,
                  ),
              },
            ]
          : []),
        ...(bill.status === "OPEN" && Number(bill.amount_paid) === 0
          ? [{ label: "Void", danger: true, onSelect: () => setVoiding(bill) }]
          : []),
      ]}
    />
  );

  return (
    <div className={listStyles.page}>
      <div className={listStyles.heading}>
        <h1 className={listStyles.title}>Bills</h1>
      </div>

      <div className={listStyles.toolbar}>
        <ListFilter id="bills-filter" value={filter} options={FILTERS} onChange={setFilter} />
        <PeriodFilter
          id="bills-period"
          state={period.state}
          onChange={period.setState}
          companies={companies}
          companyLabel="vendor"
        />
        {shown && (
          <span className={listStyles.count} aria-live="polite">
            {shown.length === 1 ? "1 bill" : `${String(shown.length)} bills`}
          </span>
        )}
        <span className={listStyles.spacer} />
        <button
          type="button"
          className={listStyles.primaryButton}
          onClick={() => void navigate(`${basePath}/new?back=${encodeURIComponent(pathname)}`)}
        >
          <PlusIcon />
          New Bill
        </button>
      </div>

      <div className={listStyles.split} data-detail={selected ? "" : undefined}>
        <div className={listStyles.listArea}>
          {isPending && (
            <TableSkeleton label="bills" columns={[200, 220, 120, 110, 110, 56]} rows={5} />
          )}

          {isError && (
            <ErrorState
              title="Could not load bills"
              code={asProblem(error).code}
              traceId={asProblem(error).trace_id}
              onRetry={() => void refetch()}
            />
          )}

          {shown && (
            <div className={listStyles.tableWrap}>
              <table className={listStyles.table}>
                <caption className={listStyles.visuallyHidden}>
                  Every bill. Select one to see its details and lines.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Bill</th>
                    <th scope="col">Vendor</th>
                    <th scope="col" className={styles.numericHead}>
                      Total
                    </th>
                    <th scope="col">Date</th>
                    <th scope="col">Due</th>
                    <th scope="col">Status</th>
                    <th scope="col" className={listStyles.actions}>
                      <span className={listStyles.visuallyHidden}>Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((bill) => {
                    const isOpen = bill.id === selected?.id;
                    return (
                      <tr
                        key={bill.id}
                        className={listStyles.row}
                        data-open={isOpen || undefined}
                        onClick={() => void navigate(`${basePath}/${bill.id}`)}
                      >
                        <th scope="row">
                          <div className={listStyles.stack}>
                            <Link
                              to={`${basePath}/${bill.id}`}
                              className={`${listStyles.primary} ${styles.nowrap}`}
                              aria-current={isOpen ? "page" : undefined}
                              onClick={(event) => event.stopPropagation()}
                            >
                              {bill.bill_no}
                            </Link>
                            <span className={`${listStyles.sub} ${styles.nowrap}`}>
                              {bill.po_no || "Standalone"} · Vendor # {bill.vendor_bill_no}
                            </span>
                          </div>
                        </th>
                        <td>
                          <div className={listStyles.stack}>
                            <span>{bill.vendor_name}</span>
                            <span className={`${listStyles.sub} ${styles.nowrap}`}>
                              {bill.vendor_gstin || "Unregistered"}
                            </span>
                          </div>
                        </td>
                        <td className={styles.numericCell}>
                          <div className={listStyles.stack}>
                            <span className={styles.amount}>{rupees(bill.total)}</span>
                            {Number(bill.amount_paid) > 0 && Number(bill.balance_due) > 0 && (
                              <span className={`${listStyles.sub} ${styles.nowrap}`}>
                                Due {rupees(bill.balance_due)}
                              </span>
                            )}
                          </div>
                        </td>
                        <td className={styles.nowrap}>{longDate(bill.bill_date)}</td>
                        <td className={styles.nowrap}>
                          {bill.due_date ? longDate(bill.due_date) : "—"}
                          {bill.days_left !== null && bill.days_left !== undefined && (
                            <div>
                              <DueTag daysLeft={bill.days_left} />
                            </div>
                          )}
                        </td>
                        <td>
                          <BillStatusBadge bill={bill} />
                        </td>
                        <td
                          className={listStyles.actions}
                          onClick={(event) => event.stopPropagation()}
                        >
                          {menu(bill)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>

              {shown.length === 0 && (
                <p className={listStyles.empty}>
                  {bills && bills.length === 0
                    ? "No bills yet. Create one from a sent purchase order, or with New Bill."
                    : query.trim()
                      ? `No ${FILTER_WORD[filter]}bills match “${query.trim()}”.`
                      : `No ${FILTER_WORD[filter]}bills.`}
                </p>
              )}
            </div>
          )}

          {billId && bills && !selected && (
            <p className={listStyles.missing} role="status">
              That bill no longer exists.{" "}
              <Link to={basePath} className={listStyles.linkButton}>
                Back to all bills
              </Link>
            </p>
          )}
        </div>

        {selected && (
          <div className={listStyles.panelSlot}>
            <BillPanel
              key={selected.id}
              bill={selected}
              menu={menu(selected)}
              onClose={() => void navigate(basePath)}
            />
          </div>
        )}
      </div>

      <BillDocument bill={viewing} onClose={() => setViewing(null)} />
      <VoidBillDialog bill={voiding} onClose={() => setVoiding(null)} />
    </div>
  );
}

/** Case-insensitive, across what somebody would type: numbers, the vendor, the GSTIN. */
function matches(bill: Bill, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [bill.bill_no, bill.vendor_bill_no, bill.po_no, bill.vendor_name, bill.vendor_gstin]
    .filter(Boolean)
    .join(" ")
    .toLowerCase()
    .includes(needle);
}
